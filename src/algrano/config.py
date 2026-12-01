"""Configuración por capas: algrano.toml < .env < variables de entorno (< flags de la CLI)."""

from __future__ import annotations

import dataclasses
import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from algrano.models import ConfigError

REASONING_EFFORTS = ("minimal", "low", "medium", "high", "xhigh")

_ENV_VARS = {
    "ALGRANO_MODEL": "model",
    "ALGRANO_REASONING_EFFORT": "reasoning_effort",
    "ALGRANO_TIMEOUT": "timeout",
}
_CODEX_KEYS = {"model": str, "reasoning_effort": str, "timeout": (int, float)}


@dataclass(frozen=True)
class Settings:
    model: str | None = None
    reasoning_effort: str | None = None
    timeout: float = 600

    def override(self, **values: Any) -> Settings:
        """Devuelve una copia aplicando solo los valores que no son None."""
        return dataclasses.replace(self, **{k: v for k, v in values.items() if v is not None})


def load_settings(
    config_path: Path | None = None,
    *,
    env: Mapping[str, str] | None = None,
    dotenv_path: Path = Path(".env"),
    default_config: Path = Path("algrano.toml"),
) -> Settings:
    """Combina TOML, `.env` y entorno real (de menor a mayor prioridad) y valida el resultado."""
    env = os.environ if env is None else env
    origins: dict[str, str] = {}
    values: dict[str, Any] = {}

    toml_path = config_path or default_config
    for key, value in _read_toml(toml_path, required=config_path is not None).items():
        values[key] = value
        origins[key] = str(toml_path)

    dotenv = _read_dotenv(dotenv_path)
    for var, key in _ENV_VARS.items():
        for source, origin in ((dotenv, f"{dotenv_path} ({var})"), (env, f"variable {var}")):
            raw = source.get(var, "")
            if raw != "":
                values[key] = _parse_timeout(raw, origin) if key == "timeout" else raw
                origins[key] = origin

    settings = Settings(**values)
    if settings.reasoning_effort is not None and settings.reasoning_effort not in REASONING_EFFORTS:
        raise ConfigError(
            f"reasoning_effort inválido ({settings.reasoning_effort!r}) en "
            f"{origins['reasoning_effort']}; valores permitidos: {', '.join(REASONING_EFFORTS)}."
        )
    if settings.timeout <= 0:
        raise ConfigError(
            f"timeout debe ser mayor que 0 (valor {settings.timeout:g}) en {origins['timeout']}."
        )
    return settings


def _parse_timeout(raw: str, origin: str) -> float:
    try:
        return float(raw)
    except ValueError:
        raise ConfigError(f"timeout no es un número ({raw!r}) en {origin}.") from None


def _read_toml(path: Path, *, required: bool) -> dict[str, Any]:
    if not path.exists():
        if required:
            raise ConfigError(f"No existe el archivo de configuración: {path}")
        return {}
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ConfigError(f"No se pudo leer {path}: {exc}") from exc

    unknown = set(data) - {"codex"}
    if unknown:
        raise ConfigError(f"Tabla desconocida {sorted(unknown)[0]!r} en {path}.")
    codex = data.get("codex", {})
    if not isinstance(codex, dict):
        raise ConfigError(f"[codex] debe ser una tabla en {path}.")
    for key, value in codex.items():
        if key not in _CODEX_KEYS:
            raise ConfigError(f"Clave desconocida {key!r} en [codex] de {path}.")
        if isinstance(value, bool) or not isinstance(value, _CODEX_KEYS[key]):
            raise ConfigError(f"Tipo inválido para {key!r} en [codex] de {path}.")
    return dict(codex)


def _read_dotenv(path: Path) -> dict[str, str]:
    """Parser mínimo de `.env`: `KEY=VALUE`, `export` opcional, comentarios y comillas."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return {}
    except OSError as exc:
        raise ConfigError(f"No se pudo leer {path}: {exc}") from exc
    result: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        line = line.removeprefix("export ").lstrip()
        key, sep, value = line.partition("=")
        if not sep:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        result[key.strip()] = value
    return result
