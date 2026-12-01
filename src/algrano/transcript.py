"""Normalización de subtítulos JSON3 de YouTube."""

from __future__ import annotations

import json
import re

from algrano.models import Segment, Track, Transcript, VideoError, VideoMeta

_WS = re.compile(r"\s+")


def _norm(text: str) -> str:
    return _WS.sub(" ", text).strip()


def _int(value: object) -> int:
    return value if isinstance(value, int) and not isinstance(value, bool) else 0


def _new_suffix(segs: list[dict], prefix: str) -> tuple[str, int]:
    """Texto nuevo tras `prefix` y desplazamiento (ms) del primer seg nuevo."""
    offset = 0
    full = _norm("".join(str(s.get("utf8", "")) for s in segs))
    acc = ""
    for seg in segs:
        acc += str(seg.get("utf8", ""))
        if len(_norm(acc)) > len(prefix):
            offset = _int(seg.get("tOffsetMs"))
            break
    return full[len(prefix) :].strip(), offset


def parse_json3(data: bytes | str) -> list[Segment]:
    """JSON3 -> segmentos ordenados por start_ms, IDs 1..n estables.
    - Cada evento con 'segs' produce texto concatenando segs[].utf8; tStartMs es el inicio.
    - Ignorar eventos sin segs, solo '\\n' o espacios; colapsar espacios.
    - Subtítulos automáticos (eventos con 'aAppend' o ventanas rodantes): cuando el texto de un
      evento repite la línea anterior ya emitida (porque YouTube re-muestra la ventana al
      actualizarla), no duplicarla. Conservar repeticiones del discurso que aparecen como
      eventos nuevos con contenido propio.
    Lanza VideoError si el JSON no es válido."""
    try:
        doc = json.loads(data)
    except (ValueError, TypeError) as exc:
        raise VideoError(f"Subtítulos JSON3 no válidos: {exc}") from exc
    events = doc.get("events") if isinstance(doc, dict) else None
    if not isinstance(events, list):
        raise VideoError("Subtítulos JSON3 sin lista 'events'")

    raw: list[tuple[int, str]] = []
    prev_text = prev_full = ""
    prev_end = -1
    for event in events:
        if not isinstance(event, dict):
            continue
        segs = event.get("segs")
        if not isinstance(segs, list):
            continue
        segs = [s for s in segs if isinstance(s, dict)]
        text = _norm("".join(str(s.get("utf8", "")) for s in segs))
        if not text:
            continue
        start = _int(event.get("tStartMs"))
        end = start + _int(event.get("dDurationMs"))
        full = text
        for known in dict.fromkeys((prev_text, prev_full)):
            if not known:
                continue
            if full == known and start < prev_end:
                text = ""
                break
            if len(full) > len(known) and full.startswith(known + " "):
                text, offset = _new_suffix(segs, known)
                start += offset
                break
        if not text:
            continue
        raw.append((start, text))
        prev_text, prev_full, prev_end = text, full, end

    raw.sort(key=lambda item: item[0])
    return [Segment(id=i, start_ms=s, text=t) for i, (s, t) in enumerate(raw, 1)]


def build_transcript(meta: VideoMeta, track: Track, segments: list[Segment]) -> Transcript:
    return Transcript(
        video_id=meta.video_id,
        title=meta.title,
        url=meta.url,
        lang=track.lang,
        origin=track.origin,
        segments=segments,
    )
