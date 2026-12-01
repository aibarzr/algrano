"""Normalización de subtítulos JSON3 de YouTube."""

from __future__ import annotations

from algrano.models import Segment, Track, Transcript, VideoMeta


def parse_json3(data: bytes | str) -> list[Segment]:
    """JSON3 -> segmentos ordenados por start_ms, IDs 1..n estables.
    - Cada evento con 'segs' produce texto concatenando segs[].utf8; tStartMs es el inicio.
    - Ignorar eventos sin segs, solo '\\n' o espacios; colapsar espacios.
    - Subtítulos automáticos (eventos con 'aAppend' o ventanas rodantes): cuando el texto de un
      evento repite la línea anterior ya emitida (porque YouTube re-muestra la ventana al
      actualizarla), no duplicarla. Conservar repeticiones del discurso que aparecen como
      eventos nuevos con contenido propio.
    Lanza VideoError si el JSON no es válido."""
    raise NotImplementedError


def build_transcript(meta: VideoMeta, track: Track, segments: list[Segment]) -> Transcript:
    raise NotImplementedError
