"""Harness de Codex CLI (`codex exec`)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from algrano.harnesses.base import Harness, Invocation, Runner, run_harness, tail
from algrano.models import ProviderError


class CodexHarness(Harness):
    name = "codex"
    label = "Codex"
    default_bin = "codex"
    efforts = ("minimal", "low", "medium", "high", "xhigh")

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
        """[bin, 'exec', '-s', 'read-only', '--skip-git-repo-check', '--ephemeral',
        '-C', tmp, '--output-schema', schema.json, '-o', last.txt, (-m model),
        (-c 'model_reasoning_effort="..."'), '-'] con el prompt por stdin."""
        cmd = [
            bin,
            "exec",
            "-s",
            "read-only",
            "--skip-git-repo-check",
            "--ephemeral",
            "-C",
            str(tmp),
            "--output-schema",
            str(schema_path),
            "-o",
            str(tmp / "last.txt"),
        ]
        if model:
            cmd += ["-m", model]
        if reasoning_effort:
            cmd += ["-c", f'model_reasoning_effort="{reasoning_effort}"']
        cmd.append("-")
        return Invocation(cmd, prompt)

    def parse(self, proc: subprocess.CompletedProcess, tmp: Path) -> str:
        try:
            return (tmp / "last.txt").read_text(encoding="utf-8")
        except OSError as exc:
            raise ProviderError(
                f"Codex no produjo respuesta. {tail(proc.stderr or '')}".strip()
            ) from exc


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
    """Envoltorio fino de `run_harness` con CodexHarness."""
    return run_harness(
        CodexHarness(),
        prompt,
        schema,
        timeout=timeout,
        bin=codex_bin,
        model=model,
        reasoning_effort=reasoning_effort,
        runner=runner,
    )
