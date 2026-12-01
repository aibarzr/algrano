"""Harness de Antigravity (CLI `agy`)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path
from typing import Any

from algrano.harnesses.base import Harness, Invocation, tail
from algrano.models import ProviderError


def _load(proc: subprocess.CompletedProcess) -> dict[str, Any] | None:
    try:
        data = json.loads(proc.stdout or "")
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


class AntigravityHarness(Harness):
    name = "antigravity"
    label = "Antigravity"
    default_bin = "agy"
    efforts = ("low", "medium", "high", "xhigh", "max")
    extra_unavailable_markers = (
        "quota",
        "resource_exhausted",
        "rate limit",
        "not signed in",
        "sign in",
        "unauthenticated",
        "permission_denied",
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
        # agy no lee stdin y el prompt debe ir pegado con "=" (separado por espacio falla).
        cmd = [
            bin,
            f"--print={prompt}",
            "--output-format",
            "json",
            "--json-schema",
            str(schema_path),
            "--mode",
            "plan",
            "--disable-slash-commands",
        ]
        if model:
            cmd += ["--model", model]
        if reasoning_effort:
            cmd += ["--effort", reasoning_effort]
        return Invocation(cmd, None)

    def error_details(self, proc: subprocess.CompletedProcess) -> tuple[str, bool | None]:
        data = _load(proc)
        if data is None:
            return super().error_details(proc)
        error = data.get("error")
        text = error if isinstance(error, str) else ""
        return (text or proc.stderr or "").strip(), None

    def parse(self, proc: subprocess.CompletedProcess, tmp: Path) -> str:
        data = _load(proc)
        if data is None:
            raise ProviderError(
                f"{self.label} no devolvió JSON: {tail(proc.stdout or proc.stderr or '')}"
            )
        if data.get("status") != "SUCCESS":
            raise self.failure(proc)
        structured = data.get("structured_output")
        if isinstance(structured, dict):
            return json.dumps(structured)
        response = data.get("response")
        return response if isinstance(response, str) else ""
