"""Invocación de `codex exec` como subproceso."""

from __future__ import annotations

import json
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from algrano.models import InvalidSummaryError, ProviderError, ProviderUnavailableError

Runner = Callable[..., subprocess.CompletedProcess]
LLM = Callable[[str, dict[str, Any]], dict[str, Any]]  # (prompt, json_schema) -> dict


def run_codex(
    prompt: str,
    schema: dict[str, Any],
    *,
    timeout: float = 600,
    codex_bin: str = "codex",
    model: str | None = None,
    reasoning_effort: str | None = None,
    runner: Runner = subprocess.run,
) -> dict[str, Any]:
    """Crea un tempdir fuera del repo (tempfile.TemporaryDirectory), escribe schema.json y ejecuta:
    [codex_bin, 'exec', '-s', 'read-only', '--skip-git-repo-check', '--ephemeral',
     '-C', tmp, '--output-schema', schema.json, '-o', last.txt, (-m model),
     (-c 'model_reasoning_effort="..."'), '-']
    con input=prompt (stdin), text=True, capture_output=True, timeout=timeout, sin shell.
    Lee last.txt y lo parsea como JSON.
    Errores: FileNotFoundError -> ProviderUnavailableError; TimeoutExpired -> ProviderError;
    returncode != 0 -> ProviderUnavailableError si stderr/stdout sugiere límite de uso,
    autenticación o login ('rate limit', 'usage limit', 'quota', 'login', 'unauthorized',
    'not logged in', '401', '429'), si no ProviderError; JSON inválido -> InvalidSummaryError."""
    with tempfile.TemporaryDirectory(prefix="algrano-codex-") as tmp:
        schema_path = Path(tmp) / "schema.json"
        last_path = Path(tmp) / "last.txt"
        schema_path.write_text(json.dumps(schema), encoding="utf-8")
        cmd = [
            codex_bin,
            "exec",
            "-s",
            "read-only",
            "--skip-git-repo-check",
            "--ephemeral",
            "-C",
            tmp,
            "--output-schema",
            str(schema_path),
            "-o",
            str(last_path),
        ]
        if model:
            cmd += ["-m", model]
        if reasoning_effort:
            cmd += ["-c", f'model_reasoning_effort="{reasoning_effort}"']
        cmd.append("-")
        try:
            proc = runner(cmd, input=prompt, text=True, capture_output=True, timeout=timeout)
        except FileNotFoundError as exc:
            raise ProviderUnavailableError(
                f"No se encontró el binario de Codex ({codex_bin!r}). Instálalo e inicia sesión."
            ) from exc
        except subprocess.TimeoutExpired as exc:
            raise ProviderError(f"Codex superó el tiempo límite de {timeout:g} s.") from exc

        if proc.returncode != 0:
            stderr = proc.stderr or ""
            stdout = proc.stdout or ""
            haystack = f"{stderr}\n{stdout}".lower()
            tail = _tail(stderr or stdout)
            msg = f"Codex terminó con código {proc.returncode}: {tail}"
            if any(marker in haystack for marker in _UNAVAILABLE_MARKERS):
                raise ProviderUnavailableError(msg)
            raise ProviderError(msg)

        try:
            raw = last_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise ProviderError(
                f"Codex no produjo respuesta. {_tail(proc.stderr or '')}".strip()
            ) from exc
        if not raw.strip():
            raise ProviderError(
                f"Codex devolvió una respuesta vacía. {_tail(proc.stderr or '')}".strip()
            )

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as exc:
        raise InvalidSummaryError(f"Codex devolvió JSON inválido: {exc}") from exc
    if not isinstance(data, dict):
        raise InvalidSummaryError("Codex devolvió un JSON que no es un objeto.")
    return data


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


def _tail(text: str, limit: int = 500) -> str:
    text = text.strip()
    return text if len(text) <= limit else "..." + text[-limit:]
