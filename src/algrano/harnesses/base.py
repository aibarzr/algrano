"""Contrato común de los harnesses (CLIs de agentes) y ejecución compartida."""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from algrano.models import InvalidSummaryError, ProviderError, ProviderUnavailableError

Runner = Callable[..., subprocess.CompletedProcess]
LLM = Callable[[str, dict[str, Any]], dict[str, Any]]  # (prompt, json_schema) -> dict

_UNAVAILABLE_MARKERS = (
    "rate limit",
    "usage limit",
    "quota",
    "login",
    "unauthorized",
    "not logged in",
    "401",
    "429",
)


@dataclass(frozen=True)
class Invocation:
    """Comando a ejecutar y, si procede, prompt que se envía por stdin."""

    cmd: list[str]
    stdin: str | None = None


class Harness:
    """Adaptador de un CLI de agente. Sin estado: solo construye comandos y parsea salidas."""

    name: str
    label: str
    default_bin: str
    efforts: tuple[str, ...]
    extra_unavailable_markers: tuple[str, ...] = ()

    def build(
        self,
        prompt: str,
        schema_path: Path,
        schema: dict[str, Any],
        tmp: Path,
        *,
        bin: str,
        model: str | None,
        reasoning_effort: str | None,
    ) -> Invocation:
        """Construye el comando; `tmp` es el directorio temporal de trabajo."""
        raise NotImplementedError

    def parse(self, proc: subprocess.CompletedProcess, tmp: Path) -> str:
        """Devuelve el texto JSON crudo de la respuesta o lanza ProviderError."""
        raise NotImplementedError

    def error_details(self, proc: subprocess.CompletedProcess) -> tuple[str, bool | None]:
        """Texto de error legible (para el mensaje y los marcadores) y, opcionalmente, una
        decisión forzada de no disponibilidad (None = decidir por marcadores).
        Por defecto: el mensaje es stderr o, si está vacío, stdout; los marcadores se buscan
        en ambos."""
        haystack = f"{proc.stderr or ''}\n{proc.stdout or ''}".lower()
        markers = _UNAVAILABLE_MARKERS + self.extra_unavailable_markers
        forced = True if any(marker in haystack for marker in markers) else None
        return (proc.stderr or proc.stdout or ""), forced

    def failure(self, proc: subprocess.CompletedProcess) -> ProviderError:
        """Clasifica un fallo (código != 0 o error dentro de una salida con código 0)."""
        text, forced = self.error_details(proc)
        if proc.returncode != 0:
            msg = f"{self.label} terminó con código {proc.returncode}: {tail(text)}"
        else:
            msg = f"{self.label} devolvió un error: {tail(text)}"
        if forced is None:
            markers = _UNAVAILABLE_MARKERS + self.extra_unavailable_markers
            forced = any(marker in text.lower() for marker in markers)
        return ProviderUnavailableError(msg) if forced else ProviderError(msg)


def run_harness(
    harness: Harness,
    prompt: str,
    schema: dict[str, Any],
    *,
    timeout: float = 600,
    bin: str | None = None,
    model: str | None = None,
    reasoning_effort: str | None = None,
    runner: Runner = subprocess.run,
) -> dict[str, Any]:
    """Ejecuta el harness en un directorio temporal fuera del repo (sin shell) y devuelve el
    JSON de la respuesta como dict.
    Errores: binario ausente -> ProviderUnavailableError; timeout -> ProviderError;
    returncode != 0 -> ProviderUnavailableError si la salida sugiere límite de uso o
    autenticación, si no ProviderError; JSON inválido -> InvalidSummaryError."""
    bin = bin or harness.default_bin
    label = harness.label
    with tempfile.TemporaryDirectory(prefix=f"algrano-{harness.name}-") as tmp_name:
        tmp = Path(tmp_name)
        schema_path = tmp / "schema.json"
        schema_path.write_text(json.dumps(schema), encoding="utf-8")
        inv = harness.build(
            prompt,
            schema_path,
            schema,
            tmp,
            bin=bin,
            model=model,
            reasoning_effort=reasoning_effort,
        )
        try:
            proc = runner(
                inv.cmd,
                input=inv.stdin,
                text=True,
                capture_output=True,
                timeout=timeout,
                cwd=tmp,
            )
        except FileNotFoundError as exc:
            raise ProviderUnavailableError(
                f"No se encontró el binario de {label} ({bin!r}). Instálalo e inicia sesión."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise ProviderError(f"{label} superó el tiempo límite de {timeout:g} s.") from exc

        if proc.returncode != 0:
            raise harness.failure(proc)

        raw = harness.parse(proc, tmp)
        if not raw.strip():
            raise ProviderError(
                f"{label} devolvió una respuesta vacía. {tail(proc.stderr or '')}".strip()
            )

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InvalidSummaryError(f"{label} devolvió JSON inválido: {exc}") from exc
    if not isinstance(data, dict):
        raise InvalidSummaryError(f"{label} devolvió un JSON que no es un objeto.")
    return data


def tail(text: str, limit: int = 500) -> str:
    text = text.strip()
    return text if len(text) <= limit else "..." + text[-limit:]
