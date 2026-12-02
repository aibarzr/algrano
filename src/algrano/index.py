"""Índice _indice.md de un canal a partir del catálogo."""

from __future__ import annotations

import re
from datetime import date
from pathlib import Path
from urllib.parse import quote

from algrano.labels import ChannelProfile
from algrano.storage import index_path, write_atomic

_EMPTY_MESSAGE = "_Todavía no hay vídeos en el catálogo._"
_STATE_LABELS = {
    "pending": "pendiente",
    "no_subtitles": "sin subtítulos",
    "failed": "fallido",
}
_NEWLINES = re.compile(r"\s*[\r\n]+\s*")


def _one_line(text: object) -> str:
    """Colapsa saltos de línea en espacios."""
    return _NEWLINES.sub(" ", str(text)).strip()


def _escape_link_text(text: str) -> str:
    return text.replace("[", "\\[").replace("]", "\\]")


def _escape_cell(text: str) -> str:
    return _one_line(text).replace("|", "\\|")


def _parse_date(upload_date: str | None) -> date | None:
    """YYYYMMDD -> date; None si falta o no es una fecha válida."""
    if not upload_date or len(upload_date) != 8 or not upload_date.isdigit():
        return None
    try:
        return date(int(upload_date[:4]), int(upload_date[4:6]), int(upload_date[6:8]))
    except ValueError:
        return None


def _format_date(upload_date: str | None) -> str:
    parsed = _parse_date(upload_date)
    return parsed.isoformat() if parsed else "fecha desconocida"


def _is_completed(video: dict) -> bool:
    return video.get("status") == "summarized" and bool(video.get("summary_file"))


def _state_label(video: dict) -> str:
    """Estado visible en la tabla; un 'summarized' sin archivo cuenta como pendiente."""
    return _STATE_LABELS.get(video.get("status"), _STATE_LABELS["pending"])


def _sort_key(video: dict) -> tuple[int, int, int]:
    """Fecha desc con las fechas desconocidas al final; empates por order asc."""
    parsed = _parse_date(video.get("upload_date"))
    order = int(video.get("order") or 0)
    if parsed is None:
        return (1, 0, order)
    return (0, -parsed.toordinal(), order)


def _summary_line(video: dict) -> str:
    title = _escape_link_text(_one_line(video.get("title") or ""))
    summary_file = quote(str(video["summary_file"]), safe="")
    line = f"- **[{title}]({summary_file})** · {_format_date(video.get('upload_date'))}"
    category = video.get("category")
    if category:
        line += f" · {_one_line(category)}"
    central_idea = video.get("central_idea")
    if central_idea:
        line += f" — {_one_line(central_idea)}"
    return line


def _profile_lines(profile: ChannelProfile | None) -> list[str]:
    if profile is None:
        return []
    lines = []
    if profile.dominant:
        lines.append(f"Temática habitual: {profile.dominant} ({profile.share} de {profile.n})")
    if profile.pivot:
        lines.append(
            f"⚠ Posible cambio de temática: últimos vídeos sobre {profile.pivot['category']}"
        )
    return lines


def _table_row(video: dict) -> str:
    title = _escape_link_text(_one_line(video.get("title") or ""))
    url = quote(str(video.get("url") or ""), safe=":/?&=#%+@,;!$'*~")
    reason = video.get("reason") or ""
    cells = [
        f"[{title}]({url})",
        _format_date(video.get("upload_date")),
        _state_label(video),
        _escape_cell(str(video.get("category") or "")),
        _escape_cell(reason),
    ]
    return "| " + " | ".join(cells) + " |"


def render_index(channel_name: str, catalog: dict, profile: ChannelProfile | None = None) -> str:
    """Markdown del índice (en español) con resúmenes ordenados por fecha desc."""
    videos = [v for v in (catalog.get("videos") or {}).values() if isinstance(v, dict)]
    ordered = sorted(videos, key=_sort_key)
    completed = [v for v in ordered if _is_completed(v)]
    pending = [v for v in ordered if not _is_completed(v)]

    counts = {label: 0 for label in _STATE_LABELS.values()}
    for video in pending:
        counts[_state_label(video)] += 1

    blocks = [f"# {_one_line(channel_name)}"]
    channel_url = catalog.get("channel_url")
    if channel_url:
        blocks.append(_one_line(channel_url))
    profile_lines = _profile_lines(profile)
    if profile_lines:
        blocks.append("  \n".join(profile_lines))
    blocks.append(
        f"Resumidos: {len(completed)} · Pendientes: {counts['pendiente']} · "
        f"Sin subtítulos: {counts['sin subtítulos']} · Fallidos: {counts['fallido']}"
    )

    if not ordered:
        blocks.append(_EMPTY_MESSAGE)
    if completed:
        blocks.append("## Resúmenes\n\n" + "\n".join(_summary_line(v) for v in completed))
    if pending:
        header = "| Vídeo | Fecha | Estado | Categoría | Motivo |\n|---|---|---|---|---|"
        rows = [_table_row(v) for v in pending]
        blocks.append("## Sin resumen\n\n" + "\n".join([header, *rows]))

    return "\n\n".join(blocks) + "\n"


def write_index(
    channel_dir: Path, channel_name: str, catalog: dict, profile: ChannelProfile | None = None
) -> Path:
    """Escribe channel_dir/_indice.md de forma atómica y devuelve su ruta."""
    path = index_path(channel_dir)
    write_atomic(path, render_index(channel_name, catalog, profile))
    return path
