"""Harnesses soportados (CLIs de agentes) y fábrica del LLM activo."""

from __future__ import annotations

from functools import partial
from typing import TYPE_CHECKING

from algrano.harnesses.antigravity import AntigravityHarness
from algrano.harnesses.base import LLM, Harness, Invocation, Runner, run_harness
from algrano.harnesses.claude import ClaudeHarness
from algrano.harnesses.codex import CodexHarness
from algrano.models import ConfigError

if TYPE_CHECKING:
    from algrano.config import Settings

HARNESSES: dict[str, Harness] = {
    h.name: h for h in (CodexHarness(), ClaudeHarness(), AntigravityHarness())
}

__all__ = [
    "HARNESSES",
    "LLM",
    "Harness",
    "Invocation",
    "Runner",
    "get_harness",
    "make_llm",
    "run_harness",
]


def get_harness(name: str) -> Harness:
    try:
        return HARNESSES[name]
    except KeyError:
        raise ConfigError(
            f"Harness desconocido ({name!r}); valores permitidos: {', '.join(HARNESSES)}."
        ) from None


def make_llm(settings: Settings) -> LLM:
    """LLM que ejecuta el harness activo de `settings` con su modelo, esfuerzo y timeout."""
    active = settings.active()
    return partial(
        run_harness,
        get_harness(active.harness),
        timeout=active.timeout,
        bin=active.bin,
        model=active.model,
        reasoning_effort=active.reasoning_effort,
    )
