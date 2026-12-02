"""Configuración por capas: algrano.toml < .env < variables de entorno (< flags de la CLI)."""

from __future__ import annotations

import dataclasses
import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from algrano.harnesses import HARNESSES, get_harness
from algrano.models import ConfigError

DEFAULT_HARNESS = "codex"
DEFAULT_TIMEOUT = 600.0

_NUMBER = (int, float)
_HARNESS_KEYS: dict[str, Any] = {
    "model": str,
    "reasoning_effort": str,
    "timeout": _NUMBER,
    "bin": str,
}
_TOP_KEYS: dict[str, Any] = {"harness": str, "timeout": _NUMBER}
# Alias heredados (solo Codex): variable obsoleta -> variable actual.
_LEGACY_ENV = {
    "ALGRANO_MODEL": "ALGRANO_CODEX_MODEL",
    "ALGRANO_REASONING_EFFORT": "ALGRANO_CODEX_REASONING_EFFORT",
}


@dataclass(frozen=True)
class HarnessSettings:
    model: str | None = None
    reasoning_effort: str | None = None
    timeout: float | None = None
    bin: str | None = None


@dataclass(frozen=True)
class ResolvedSettings:
    """Valores efectivos del harness activo."""

    harness: str
    model: str | None
    reasoning_effort: str | None
    timeout: float
    bin: str


@dataclass(frozen=True)
class Settings:
    harness: str = DEFAULT_HARNESS
    timeout: float = DEFAULT_TIMEOUT
    harnesses: Mapping[str, HarnessSettings] = field(default_factory=dict)
    # Avisos generados al cargar (p. ej. variables obsoletas); la CLI los imprime.
    warnings: tuple[str, ...] = ()
    # Origen de cada valor: ("", clave) para claves globales, (harness, clave) para tablas.
    # Los valores por defecto no tienen entrada.
    origins: Mapping[tuple[str, str], str] = field(default_factory=dict)

    def table(self, name: str | None = None) -> HarnessSettings:
        return self.harnesses.get(name or self.harness, HarnessSettings())

    def active(self) -> ResolvedSettings:
        harness = get_harness(self.harness)
        table = self.table()
        return ResolvedSettings(
            harness=harness.name,
            model=table.model,
            reasoning_effort=table.reasoning_effort,
            timeout=table.timeout if table.timeout is not None else self.timeout,
            bin=table.bin or harness.default_bin,
        )

    def override(
        self,
        harness: str | None = None,
        model: str | None = None,
        reasoning_effort: str | None = None,
        timeout: float | None = None,
    ) -> Settings:
        """Aplica los flags de la CLI. `harness` cambia el activo; el resto se aplica a la tabla
        del harness activo resultante. Valida el esfuerzo contra ese harness."""
        if harness is not None:
            get_harness(harness)
        new = dataclasses.replace(self, harness=harness or self.harness)
        changes = {
            k: v
            for k, v in (
                ("model", model),
                ("reasoning_effort", reasoning_effort),
                ("timeout", timeout),
            )
            if v is not None
        }
        if changes:
            table = dataclasses.replace(new.table(), **changes)
            new = dataclasses.replace(new, harnesses={**new.harnesses, new.harness: table})
        _check_effort(new.harness, new.table().reasoning_effort)
        return new


def _check_effort(name: str, effort: str | None, origin: str | None = None) -> None:
    if effort is None:
        return
    efforts = get_harness(name).efforts
    if effort not in efforts:
        where = f" en {origin}" if origin else ""
        raise ConfigError(
            f"{name} no admite {effort!r}{where}; valores permitidos: {', '.join(efforts)}."
        )


def load_settings(
    config_path: Path | None = None,
    *,
    env: Mapping[str, str] | None = None,
    dotenv_path: Path = Path(".env"),
    default_config: Path = Path("algrano.toml"),
) -> Settings:
    """Combina TOML, `.env` y entorno real (de menor a mayor prioridad) y valida el resultado."""
    env = os.environ if env is None else env
    warnings: list[str] = []
    top: dict[str, Any] = {}
    tables: dict[str, dict[str, Any]] = {name: {} for name in HARNESSES}
    # origen de cada valor: ("", clave) para top-level, (harness, clave) para tablas
    origins: dict[tuple[str, str], str] = {}

    toml_path = config_path or default_config
    data = _read_toml(toml_path, required=config_path is not None)
    for key, value in data.items():
        if key in HARNESSES:
            for k, v in value.items():
                tables[key][k] = v
                origins[(key, k)] = f"{toml_path} ([{key}])"
        else:
            top[key] = value
            origins[("", key)] = str(toml_path)

    dotenv = _read_dotenv(dotenv_path)
    for source, label in ((dotenv, str(dotenv_path)), (env, "variable")):
        # Los alias heredados se aplican antes para que la variable específica gane.
        for legacy, current in _LEGACY_ENV.items():
            if source.get(legacy, "") != "":
                warnings.append(f"aviso: {legacy} está obsoleta; usa {current}.")
                _apply_env(legacy, source[legacy], source, label, top, tables, origins, current)
        for var in _env_vars():
            if source.get(var, "") != "":
                _apply_env(var, source[var], source, label, top, tables, origins, var)

    harness = top.get("harness", DEFAULT_HARNESS)
    if harness not in HARNESSES:
        raise ConfigError(
            f"harness desconocido ({harness!r}) en {origins[('', 'harness')]}; "
            f"valores permitidos: {', '.join(HARNESSES)}."
        )
    timeout = top.get("timeout", DEFAULT_TIMEOUT)
    if timeout <= 0:
        raise ConfigError(
            f"timeout debe ser mayor que 0 (valor {timeout:g}) en {origins[('', 'timeout')]}."
        )
    harnesses: dict[str, HarnessSettings] = {}
    for name, values in tables.items():
        effort = values.get("reasoning_effort")
        if effort is not None:
            _check_effort(name, effort, origins[(name, "reasoning_effort")])
        t = values.get("timeout")
        if t is not None and t <= 0:
            raise ConfigError(
                f"timeout debe ser mayor que 0 (valor {t:g}) en {origins[(name, 'timeout')]}."
            )
        harnesses[name] = HarnessSettings(**values)
    return Settings(harness, timeout, harnesses, tuple(warnings), origins)


def _env_vars() -> list[str]:
    names = ["ALGRANO_HARNESS", "ALGRANO_TIMEOUT"]
    for name in HARNESSES:
        names += [f"ALGRANO_{name.upper()}_{key.upper()}" for key in _HARNESS_KEYS]
    return names


def _apply_env(
    var: str,
    raw: str,
    source: Mapping[str, str],
    label: str,
    top: dict[str, Any],
    tables: dict[str, dict[str, Any]],
    origins: dict[tuple[str, str], str],
    target: str,
) -> None:
    """Vuelca `raw` en la clave que designa la variable `target` (nombre actual)."""
    origin = f"{label} {var}" if label == "variable" else f"{label} ({var})"
    name_key = target.removeprefix("ALGRANO_")
    if name_key in ("HARNESS", "TIMEOUT"):
        key = name_key.lower()
        top[key] = _parse_timeout(raw, origin) if key == "timeout" else raw
        origins[("", key)] = origin
        return
    harness, _, key = name_key.lower().partition("_")
    value: Any = _parse_timeout(raw, origin) if key == "timeout" else raw
    tables[harness][key] = value
    origins[(harness, key)] = origin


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

    result: dict[str, Any] = {}
    for key, value in data.items():
        if key in HARNESSES:
            if not isinstance(value, dict):
                raise ConfigError(f"[{key}] debe ser una tabla en {path}.")
            for k, v in value.items():
                _check_key(k, v, _HARNESS_KEYS, f"[{key}] de {path}")
            result[key] = dict(value)
        elif key in _TOP_KEYS:
            _check_key(key, value, _TOP_KEYS, str(path))
            result[key] = value
        elif isinstance(value, dict):
            raise ConfigError(f"Tabla desconocida {key!r} en {path}.")
        else:
            raise ConfigError(f"Clave desconocida {key!r} en {path}.")
    return result


def _check_key(key: str, value: Any, allowed: dict[str, Any], where: str) -> None:
    if key not in allowed:
        raise ConfigError(f"Clave desconocida {key!r} en {where}.")
    if isinstance(value, bool) or not isinstance(value, allowed[key]):
        raise ConfigError(f"Tipo inválido para {key!r} en {where}.")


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
