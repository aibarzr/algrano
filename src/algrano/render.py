"""Markdown del resumen."""

from __future__ import annotations

from algrano.models import Summary, Transcript


def render_markdown(transcript: Transcript, summary: Summary) -> str:
    """Formato:
    # <título>

    - Vídeo: <url canónica>
    - Pista: <lang> · manual|automática
    (si auto: > Aviso: resumen basado en subtítulos automáticos; pueden contener errores.)

    ## Idea central
    <central_idea>

    ## Puntos clave
    1. <texto> ([mm:ss](<timestamp_url>), [mm:ss](...))
    ## Ejemplos   (solo si hay)
    - <texto> ([mm:ss](...))
    Los enlaces usan urls.timestamp_url con start_ms de cada segmento citado, en orden de tiempo.
    Formato de tiempo: m:ss, o h:mm:ss si ≥ 1 h."""
    raise NotImplementedError
