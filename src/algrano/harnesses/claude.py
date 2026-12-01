"""Harness de Claude Code (CLI `claude`)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from algrano.harnesses.base import Harness, Invocation, tail
from algrano.models import ProviderError

_UNAVAILABLE_STATUSES = (401, 403, 429, 529)


def _load(proc: subprocess.CompletedProcess) -> dict[str, Any] | None:
    try:
        data = json.loads(proc.stdout or "")
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


class ClaudeHarness(Harness):
    name = "claude"
    label = "Claude Code"
    default_bin = "claude"
    efforts = ("low", "medium", "high", "xhigh", "max")
    extra_unavailable_markers = (
        "usage limit",
        "limit reached",
        "hit your limit",
        "credit balance",
        "invalid api key",
        "/login",
        "authentication",
    )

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
        cmd = [
            bin,
            "-p",
            "--output-format",
            "json",
            "--json-schema",
            json.dumps(schema),
            "--tools",
            "",
            "--no-session-persistence",
            "--strict-mcp-config",
            "--disable-slash-commands",
        ]
        if model:
            cmd += ["--model", model]
        if reasoning_effort:
            cmd += ["--effort", reasoning_effort]
        return Invocation(cmd, prompt)

    def error_details(self, proc: subprocess.CompletedProcess) -> tuple[str, bool | None]:
        data = _load(proc)
        if data is None:
            return super().error_details(proc)
        result = data.get("result")
        text = result if isinstance(result, str) else ""
        text = f"{text}\n{proc.stderr or ''}".strip()
        forced = True if data.get("api_error_status") in _UNAVAILABLE_STATUSES else None
        return text, forced

    def parse(self, proc: subprocess.CompletedProcess, tmp: Path) -> str:
        data = _load(proc)
        if data is None:
            raise ProviderError(
                f"{self.label} no devolvió JSON: {tail(proc.stdout or proc.stderr or '')}"
            )
        if data.get("is_error"):
            raise self.failure(proc)
        structured = data.get("structured_output")
        if isinstance(structured, dict):
            return json.dumps(structured)
        result = data.get("result")
        return result if isinstance(result, str) else ""
