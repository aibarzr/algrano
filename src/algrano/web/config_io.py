"""Lectura y escritura de algrano.toml desde la interfaz web.

El serializador es mínimo: cubre el esquema de la configuración (claves de nivel superior, una
tabla por harness y la tabla [labels] con su subtabla aliases). Los comentarios del archivo
original no se conservan.
"""

from __future__ import annotations

import math
import os
import re
import shutil
import tempfile
import tomllib
from pathlib import Path
from typing import Any

from algrano.config import load_settings
from algrano.models import ConfigError
from algrano.storage import write_atomic

HEADER = "# Generado por la interfaz web de AlGrano (los comentarios no se conservan)."
_TOP_ORDER = ("harness", "timeout")
_BARE_KEY = re.compile(r"^[A-Za-z0-9_-]+$")
_ESCAPES = {
    "\\": "\\\\",
    '"': '\\"',
    "\b": "\\b",
    "\t": "\\t",
    "\n": "\\n",
    "\f": "\\f",
    "\r": "\\r",
}


def backup_path(path: Path) -> Path:
    """Copia que `save_config` deja junto al archivo antes de reescribirlo."""
    return path.with_name(path.name + ".bak")


def read_config(path: Path) -> dict[str, Any]:
    """Contenido crudo del TOML. `{}` si el archivo no existe."""
    if not path.exists():
        return {}
    try:
        return tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"No se pudo leer {path}: {exc}") from exc


def _quote(text: str) -> str:
    out = []
    for ch in text:
        if ch in _ESCAPES:
            out.append(_ESCAPES[ch])
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append(f"\\u{ord(ch):04X}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _scalar(key: str, value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return _quote(value)
    if isinstance(value, list):
        return "[" + ", ".join(_scalar(key, item) for item in value) + "]"
    if not isinstance(value, (int, float)):
        raise ConfigError(f"Valor no soportado para {key!r}: {value!r}.")
    if isinstance(value, float) and not math.isfinite(value):
        raise ConfigError(f"Valor no finito para {key!r}: {value!r}.")
    return repr(value)


def _is_empty(value: Any) -> bool:
    return value is None or value == ""


def _check_key(key: str) -> None:
    if not _BARE_KEY.match(key):
        raise ConfigError(f"Nombre de clave no válido: {key!r}.")


def dump_toml(data: dict[str, Any]) -> str:
    """Serializa `data` como TOML. Omite valores None y cadenas vacías."""
    lines = [HEADER]
    top = {k: v for k, v in data.items() if not isinstance(v, dict)}
    tables = {k: v for k, v in data.items() if isinstance(v, dict)}

    def top_rank(key: str) -> tuple[int, str]:
        return (_TOP_ORDER.index(key) if key in _TOP_ORDER else len(_TOP_ORDER), key)

    for key in sorted(top, key=top_rank):
        _check_key(key)
        if not _is_empty(top[key]):
            lines.append(f"{key} = {_scalar(key, top[key])}")

    for name, table in tables.items():
        _check_key(name)
        items = {k: v for k, v in table.items() if not _is_empty(v)}
        if not items:
            continue
        lines.append("")
        lines.append(f"[{name}]")
        subtables = {}
        for key, value in items.items():
            _check_key(key)
            if isinstance(value, dict):
                subtables[key] = value
            else:
                lines.append(f"{key} = {_scalar(f'{name}.{key}', value)}")
        for sub, subtable in subtables.items():
            entries = {k: v for k, v in subtable.items() if not _is_empty(v)}
            if not entries:
                continue
            lines.append("")
            lines.append(f"[{name}.{sub}]")
            for key, value in entries.items():
                # Las claves de subtablas (alias de etiquetas) pueden llevar caracteres libres.
                shown = key if _BARE_KEY.match(key) else _quote(key)
                lines.append(f"{shown} = {_scalar(f'{name}.{sub}.{key}', value)}")
    return "\n".join(lines) + "\n"


def save_config(path: Path, data: dict[str, Any]) -> None:
    """Valida `data` y reemplaza `path` por su serialización.

    El texto se escribe primero en un temporal del mismo directorio y se valida con
    `load_settings`; si falla, el archivo original no se toca. Si existe, se copia a `.bak`.
    """
    if "labels" not in data:
        # El formulario de Ajustes no edita [labels]: se conserva la del archivo existente.
        existing = read_config(path).get("labels")
        if isinstance(existing, dict):
            data = {**data, "labels": existing}
    text = dump_toml(data)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".check")
    tmp = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        no_dotenv = tmp.with_name(tmp.name + ".no-dotenv")
        try:
            load_settings(tmp, env={}, dotenv_path=no_dotenv)
        except ConfigError as exc:
            # Que el mensaje muestre la ruta real y no la del temporal.
            raise ConfigError(str(exc).replace(str(tmp), str(path))) from None
        if path.exists():
            shutil.copy2(path, backup_path(path))
        write_atomic(path, text)
    finally:
        tmp.unlink(missing_ok=True)
