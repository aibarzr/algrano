"""Markdown del resumen."""

from __future__ import annotations

from algrano.models import Labels, Point, Segment, Summary, Transcript
from algrano.urls import timestamp_url

_AUTO_WARNING = "> Aviso: resumen basado en subtítulos automáticos; pueden contener errores."


def format_timestamp(ms: int) -> str:
    """m:ss, o h:mm:ss si ≥ 1 h. Trunca a segundos enteros (ms // 1000)."""
    total = max(ms, 0) // 1000
    hours, rest = divmod(total, 3600)
    minutes, seconds = divmod(rest, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{seconds:02d}"
    return f"{minutes}:{seconds:02d}"


def _cited_segments(transcript: Transcript, point: Point) -> list[Segment]:
    by_id = {segment.id: segment for segment in transcript.segments}
    found = {
        by_id[segment_id].id: by_id[segment_id]
        for segment_id in point.segment_ids
        if segment_id in by_id
    }
    return sorted(found.values(), key=lambda segment: (segment.start_ms, segment.id))


CLUSTER_GAP_MS = 30_000  # segmentos citados a menos de 30 s comparten un único enlace


def _link_groups(segments: list[Segment]) -> list[list[Segment]]:
    """Segmentos citados agrupados por cercanía (el primero de cada grupo da el enlace)."""
    groups: list[list[Segment]] = []
    previous: Segment | None = None
    for segment in segments:
        if previous is None or segment.start_ms - previous.start_ms > CLUSTER_GAP_MS:
            groups.append([])
        groups[-1].append(segment)
        previous = segment
    return groups


def _link_starts(segments: list[Segment]) -> list[Segment]:
    """Primer segmento de cada grupo de citas cercanas en el tiempo."""
    return [group[0] for group in _link_groups(segments)]


def point_link_groups(transcript: Transcript, point: Point) -> list[list[Segment]]:
    """Grupos de segmentos citados por un punto; cada grupo corresponde a un enlace."""
    return _link_groups(_cited_segments(transcript, point))


def point_links(transcript: Transcript, point: Point) -> list[tuple[str, int, str]]:
    """Enlaces de un punto: (etiqueta m:ss, segundos, URL con marca de tiempo)."""
    return [
        (
            format_timestamp(segment.start_ms),
            max(segment.start_ms, 0) // 1000,
            timestamp_url(transcript.url, segment.start_ms),
        )
        for segment in _link_starts(_cited_segments(transcript, point))
    ]


def _render_point(transcript: Transcript, point: Point) -> str:
    links = [f"[{label}]({url})" for label, _, url in point_links(transcript, point)]
    if not links:
        return point.text
    return f"{point.text} ({', '.join(links)})"


def render_markdown(transcript: Transcript, summary: Summary, labels: Labels | None = None) -> str:
    """Formato:
    # <título>

    - Vídeo: <url canónica>
    - Pista: <lang> · manual|automática
    - Categoría: <categoría>        (solo si hay labels con categoría)
    - Etiquetas: #a #b              (solo si hay etiquetas)
    (si auto: > Aviso: resumen basado en subtítulos automáticos; pueden contener errores.)

    ## Idea central
    <central_idea>

    ## Resumen   (solo si hay; un párrafo por punto de overview, separados por línea en blanco)
    <texto> ([mm:ss](<timestamp_url>), ...)

    ## Puntos clave
    1. <texto> ([mm:ss](<timestamp_url>), [mm:ss](...))
    ## Ejemplos   (solo si hay)
    - <texto> ([mm:ss](...))
    Los enlaces usan urls.timestamp_url con start_ms de cada segmento citado, en orden de tiempo.
    Formato de tiempo: m:ss, o h:mm:ss si ≥ 1 h."""
    title = " ".join(transcript.title.splitlines()).strip()
    origin_label = "manual" if transcript.origin == "manual" else "automática"

    meta_lines = [f"- Vídeo: {transcript.url}", f"- Pista: {transcript.lang} · {origin_label}"]
    if labels is not None and labels.category:
        meta_lines.append(f"- Categoría: {labels.category}")
    if labels is not None and labels.tags:
        meta_lines.append("- Etiquetas: " + " ".join(f"#{tag}" for tag in labels.tags))
    header = [f"# {title}", "\n".join(meta_lines)]
    if transcript.origin == "auto":
        header.append(_AUTO_WARNING)

    blocks = ["\n\n".join(header)]
    blocks.append(f"## Idea central\n{summary.central_idea}")

    if summary.overview:
        paragraphs = "\n\n".join(_render_point(transcript, point) for point in summary.overview)
        blocks.append(f"## Resumen\n{paragraphs}")

    key_points = "\n".join(
        f"{number}. {_render_point(transcript, point)}"
        for number, point in enumerate(summary.key_points, start=1)
    )
    blocks.append(f"## Puntos clave\n{key_points}" if key_points else "## Puntos clave")

    if summary.examples:
        examples = "\n".join(f"- {_render_point(transcript, point)}" for point in summary.examples)
        blocks.append(f"## Ejemplos\n{examples}")

    return "\n\n".join(blocks) + "\n"
