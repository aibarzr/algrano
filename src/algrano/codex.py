"""Invocación de `codex exec` como subproceso."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from typing import Any

Runner = Callable[..., subprocess.CompletedProcess]
LLM = Callable[[str, dict[str, Any]], dict[str, Any]]  # (prompt, json_schema) -> dict


def run_codex(
    prompt: str,
    schema: dict[str, Any],
    *,
    timeout: float = 600,
    codex_bin: str = "codex",
    model: str | None = None,
    runner: Runner = subprocess.run,
) -> dict[str, Any]:
    """Crea un tempdir fuera del repo (tempfile.TemporaryDirectory), escribe schema.json y ejecuta:
    [codex_bin, 'exec', '-s', 'read-only', '--skip-git-repo-check', '--ephemeral',
     '-C', tmp, '--output-schema', schema.json, '-o', last.txt, (-m model), '-']
    con input=prompt (stdin), text=True, capture_output=True, timeout=timeout, sin shell.
    Lee last.txt y lo parsea como JSON.
    Errores: FileNotFoundError -> ProviderUnavailableError; TimeoutExpired -> ProviderError;
    returncode != 0 -> ProviderUnavailableError si stderr/stdout sugiere límite de uso,
    autenticación o login ('rate limit', 'usage limit', 'quota', 'login', 'unauthorized',
    'not logged in', '401', '429'), si no ProviderError; JSON inválido -> InvalidSummaryError."""
    raise NotImplementedError
