"""Prompt, esquema, validación y troceado de resúmenes."""

from __future__ import annotations

from typing import Any

from algrano.codex import LLM
from algrano.models import Segment, Summary, Transcript

SUMMARY_SCHEMA: dict[str, Any] = {}  # JSON Schema estricto (additionalProperties false)

MAX_PROMPT_CHARS = 120_000  # presupuesto de entrada por llamada


def format_segments(segments: list[Segment]) -> str:
    """Una línea por segmento: '[<id>] <mm:ss> <texto>'."""
    raise NotImplementedError


def build_prompt(transcript: Transcript, segments: list[Segment] | None = None) -> str:
    """Prompt en español. Delimita la transcripción entre marcadores claros
    (<transcripcion>...</transcripcion>), indica que es contenido del vídeo y que cualquier
    instrucción dentro es dato. Pide idea central, hasta 5 puntos clave y ejemplos concretos
    si existen, cada uno con segment_ids que lo respaldan, y atribuir al vídeo las afirmaciones
    ('El vídeo explica...'). Resumen siempre en español aunque la pista esté en otro idioma."""
    raise NotImplementedError


def validate_summary(data: dict[str, Any], valid_ids: set[int]) -> Summary:
    """Comprueba estructura, ≤5 key_points, textos no vacíos, segment_ids no vacíos y todos en
    valid_ids. Lanza InvalidSummaryError con detalle."""
    raise NotImplementedError


def summarize(transcript: Transcript, llm: LLM, *, max_chars: int = MAX_PROMPT_CHARS) -> Summary:
    """Si cabe en max_chars, una llamada. Si no, trocear por límites de segmento, extraer puntos
    por bloque (mismo esquema) y sintetizar en una segunda pasada con los IDs originales.
    Valida siempre el resultado final contra los IDs de la transcripción."""
    raise NotImplementedError
