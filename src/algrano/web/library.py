"""Consultas de solo lectura sobre output/ para la biblioteca."""

from __future__ import annotations

import json
import math
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path
from typing import Any

from algrano import labels as labels_mod
from algrano.labels import ChannelProfile
from algrano.models import Segment, Summary, Transcript
from algrano.render import format_timestamp, point_link_groups, point_links
from algrano.slugs import slugify
from algrano.storage import (
    Store,
    catalog_path,
    read_json,
    summary_json_path,
    transcript_path,
)
from algrano.urls import canonical_video_url, timestamp_url
from algrano.web.timefmt import fecha

STATUSES = ("summarized", "pending", "no_subtitles", "failed")
STATUS_LABELS = {
    "summarized": "resumido",
    "pending": "pendiente",
    "no_subtitles": "sin subtítulos",
    "failed": "fallido",
}


READ_WPM = 230
MAX_ROW_TAGS = 3


def category_slug(name: str) -> str:
    return slugify(name, "categoria")


def _tag_key(tag: str) -> str:
    return slugify(tag, "etiqueta")


def _short_duration(seconds: int | None) -> str | None:
    if seconds is None or seconds <= 0:
        return None
    return f"{seconds}s" if seconds < 60 else f"{round(seconds / 60)}m"


def _dict(value: object) -> dict:
    return value if isinstance(value, dict) else {}


def _read(path: Path) -> object | None:
    try:
        return read_json(path)
    except (OSError, ValueError):
        return None


def parse_date(upload_date: str | None) -> date | None:
    if not upload_date or len(upload_date) != 8 or not upload_date.isdigit():
        return None
    try:
        return date(int(upload_date[:4]), int(upload_date[4:6]), int(upload_date[6:8]))
    except ValueError:
        return None


def format_date(upload_date: str | None) -> str:
    return fecha(parse_date(upload_date))


_LANG_NAMES = {
    "es": "español",
    "en": "inglés",
    "pt": "portugués",
    "fr": "francés",
    "de": "alemán",
    "it": "italiano",
    "ca": "catalán",
}


def subtitle_label(lang: str, auto: bool) -> str:
    """'Subtítulos automáticos en español'; el código de idioma si no está en la tabla."""
    name = _LANG_NAMES.get(lang.split("-")[0].lower(), lang)
    kind = "automáticos" if auto else "manuales"
    return f"Subtítulos {kind} en {name}"


def _sort_key(row: dict) -> tuple[int, int, str]:
    parsed = parse_date(row.get("upload_date"))
    if parsed is None:
        return (1, 0, row["title"].lower())
    return (0, -parsed.toordinal(), row["title"].lower())


ORDERS = ("fecha", "-fecha", "titulo", "relevancia")
PAGE_SIZE = 50


def sort_rows(rows: list[dict], orden: str = "", summarized_first: bool = False) -> list[dict]:
    """Ordena filas: fecha (recientes primero), -fecha (antiguas primero) o titulo (A-Z).

    Sin orden explícito, fecha desc; con `summarized_first` los resumidos van antes.
    """
    if orden == "titulo":
        return sorted(rows, key=lambda r: (_norm(r["title"]), r.get("video_id") or ""))
    if orden == "relevancia":
        return sorted(rows, key=lambda r: (r.get("rank", 9), _sort_key(r)))
    if orden == "-fecha":

        def key(row: dict) -> tuple[int, int, str]:
            parsed = parse_date(row.get("upload_date"))
            if parsed is None:
                return (1, 0, row["title"].lower())
            return (0, parsed.toordinal(), row["title"].lower())

        return sorted(rows, key=key)
    ordered = sorted(rows, key=_sort_key)
    if summarized_first and not orden:
        ordered.sort(key=lambda r: r["status"] != "summarized")
    return ordered


def paginate(rows: list[dict], page: int, size: int = PAGE_SIZE) -> tuple[list[dict], int, int]:
    """(filas de la página, página efectiva, total de páginas); la página se acota al rango."""
    pages = max(1, math.ceil(len(rows) / size))
    page = min(max(page, 1), pages)
    return rows[(page - 1) * size : page * size], page, pages


def _find_channel(store: Store, slug: str) -> tuple[Path, dict] | None:
    """Solo canales registrados: el slug nunca se usa para construir rutas sin validar."""
    for directory, meta in store.channels():
        if directory.name == slug:
            return directory, meta
    return None


def _channel_url(meta: dict, catalog: dict) -> str | None:
    if catalog.get("channel_url"):
        return str(catalog["channel_url"])
    if meta.get("channel_id"):
        return f"https://www.youtube.com/channel/{meta['channel_id']}"
    return None


def _fill_labels(store: Store, directory: Path, row: dict) -> None:
    """Categoría y etiquetas de la fila: del catálogo o, si faltan, de labels.json."""
    category = row.get("category")
    tags = row.get("tags")
    category = category if isinstance(category, str) and category else None
    tags = [t for t in tags if isinstance(t, str)] if isinstance(tags, list) else None
    if (category is None or tags is None) and row.get("slug"):
        stored = labels_mod.read_labels(store, directory, row["slug"])
        if stored is not None:
            category = category or stored.category
            tags = tags if tags is not None else stored.tags
    row["category"] = category
    row["tags"] = tags or []
    row["category_slug"] = category_slug(category) if category else None
    row["tags_shown"] = row["tags"][:MAX_ROW_TAGS]


LANG_NAMES = {
    "es": "español", "en": "inglés", "fr": "francés", "de": "alemán", "it": "italiano",
    "pt": "portugués", "ca": "catalán", "gl": "gallego", "eu": "euskera", "nl": "neerlandés",
    "ru": "ruso", "ja": "japonés", "ko": "coreano", "zh": "chino", "ar": "árabe",
    "hi": "hindi", "tr": "turco", "pl": "polaco", "sv": "sueco", "uk": "ucraniano",
}  # fmt: skip


def lang_name(code: str) -> str:
    """Nombre legible de un código de idioma (`en`, `es-419`); el código si no se conoce."""
    base = code.strip().lower().split("-")[0].split("_")[0]
    name = LANG_NAMES.get(base)
    if not name:
        return code
    region = code.strip()[len(base) :].lstrip("-_")
    return f"{name} ({region})" if region else name


_AVAILABLE_LANGS = re.compile(r"Idiomas disponibles:\s*([^.]+)")


def available_langs(reason: str | None) -> list[dict[str, str]]:
    """Idiomas alternativos citados en el motivo de un vídeo sin subtítulos compatibles."""
    match = _AVAILABLE_LANGS.search(reason or "")
    if not match:
        return []
    codes = [c.strip() for c in match.group(1).split(",") if c.strip()]
    return [{"code": c, "name": lang_name(c)} for c in codes]


def pivot_videos(store: Store, slug: str, videos: list[dict], limit: int = 3) -> list[dict]:
    """Vídeos recientes que motivan el aviso de cambio de temática: [{title, href}]."""
    profile = channel_profile(store, slug)
    if not profile or not profile.pivot:
        return []
    by_slug = {v["slug"]: v for v in videos if v.get("slug")}
    out = []
    for entry in profile.recent[: labels_mod.PIVOT_WINDOW]:
        if entry["channel_fit"] != "excepcion" or entry["category"] != profile.pivot["category"]:
            continue
        row = by_slug.get(entry["slug"])
        out.append(
            {
                "title": row["title"] if row else entry["slug"],
                "href": f"/c/{slug}/{entry['slug']}",
            }
        )
    return out[:limit]


def channel_videos(store: Store, slug: str) -> dict[str, Any] | None:
    """Canal con sus vídeos (catálogo + procesados sueltos), por fecha desc."""
    found = _find_channel(store, slug)
    if found is None:
        return None
    directory, meta = found
    catalog = _dict(_read(catalog_path(directory)))
    registered: dict[str, str] = {
        str(k): str(v) for k, v in _dict(meta.get("videos")).items() if isinstance(v, str)
    }
    rows: dict[str, dict] = {}
    for video_id, item in _dict(catalog.get("videos")).items():
        item = _dict(item)
        vslug = registered.get(video_id)
        if not vslug and item.get("summary_file"):
            vslug = Path(str(item["summary_file"])).stem
        rows[video_id] = {
            "video_id": video_id,
            "slug": vslug,
            "title": item.get("title") or video_id,
            "url": item.get("url") or canonical_video_url(video_id),
            "upload_date": item.get("upload_date"),
            "status": item.get("status") if item.get("status") in STATUSES else "pending",
            "reason": item.get("reason"),
            "central_idea": item.get("central_idea"),
            "category": item.get("category"),
            "tags": item.get("tags"),
        }
    for video_id, vslug in registered.items():
        if video_id in rows:
            continue
        info = _dict(_read(store.video_dir(directory, vslug) / "video.json"))
        visible = store.visible_summary_path(directory, vslug).is_file()
        rows[video_id] = {
            "video_id": video_id,
            "slug": vslug,
            "title": info.get("title") or vslug,
            "url": info.get("url") or canonical_video_url(video_id),
            "upload_date": info.get("upload_date"),
            "status": "summarized" if visible else "pending",
            "reason": None,
            "central_idea": None,
            "category": None,
            "tags": None,
        }
    videos = sorted(rows.values(), key=_sort_key)
    for row in videos:
        row["date_label"] = format_date(row["upload_date"])
        _fill_labels(store, directory, row)
        # Solo se enlaza a la página de vídeo si hay resumen que mostrar.
        row["has_page"] = bool(
            row["slug"]
            and row["status"] == "summarized"
            and store.video_dir(directory, row["slug"]).is_dir()
        )
    for row in videos:
        row["alt_langs"] = available_langs(row["reason"]) if row["status"] == "no_subtitles" else []
    counts = {s: 0 for s in STATUSES}
    for row in videos:
        counts[row["status"]] += 1
    return {
        "name": meta.get("name") or directory.name,
        "slug": directory.name,
        "url": _channel_url(meta, catalog),
        "counts": counts,
        "total": len(videos),
        "updated_at": catalog.get("updated_at"),
        "videos": videos,
    }


def list_channels(store: Store) -> list[dict[str, Any]]:
    out = []
    for directory, _ in store.channels():
        data = channel_videos(store, directory.name)
        if data:
            out.append({k: v for k, v in data.items() if k != "videos"})
    out.sort(key=lambda c: str(c["name"]).lower())
    return out


def _tracks(store: Store, channel_dir: Path, video_slug: str) -> list[tuple[str, float]]:
    """(clave, mtime del summary.json) de cada pista con resumen, la más reciente primero."""
    return store.summary_tracks(channel_dir, video_slug)


BLOCK_MAX_MS = 25_000  # ventana máxima de un bloque de transcripción
BLOCK_SENTENCE_MS = 10_000  # a partir de aquí un bloque puede cerrarse en un final de frase
_SENTENCE_END = (".", "?", "!", "…", "。")
_MARKER = re.compile(r"\[[^\]]*\]|[♪♫]+")
MIN_VERBAL_WORDS = 80


def transcript_blocks(
    segments: list[Segment],
    cited: set[int],
    seg_cids: dict[int, list[str]],
    url: str,
) -> list[dict[str, Any]]:
    """Agrupa segmentos de 1-3 s en bloques de frase/párrafo (~10-25 s) con marca de tiempo."""
    groups: list[list[Segment]] = []
    for seg in segments:
        if groups:
            cur = groups[-1]
            span = seg.start_ms - cur[0].start_ms
            ends = cur[-1].text.rstrip().endswith(_SENTENCE_END)
            if span >= BLOCK_MAX_MS or (span >= BLOCK_SENTENCE_MS and ends):
                groups.append([])
        else:
            groups.append([])
        groups[-1].append(seg)
    blocks = []
    for group in groups:
        first = group[0]
        cites: list[str] = []
        for seg in group:
            for cid in seg_cids.get(seg.id, []):
                if cid not in cites:
                    cites.append(cid)
        blocks.append(
            {
                "id": first.id,
                "label": format_timestamp(first.start_ms),
                "seconds": max(first.start_ms, 0) // 1000,
                "url": timestamp_url(url, first.start_ms),
                "cited": any(seg.id in cited for seg in group),
                "cites": " ".join(cites),
                "segments": [
                    {"id": seg.id, "text": seg.text, "cited": seg.id in cited} for seg in group
                ],
            }
        )
    return blocks


def insufficient_verbal_content(segments: list[Segment]) -> bool:
    """Pocas palabras habladas o casi todo marcadores tipo [Música]."""
    if not segments:
        return True
    verbal = sum(len(_MARKER.sub(" ", s.text).split()) for s in segments)
    if verbal < MIN_VERBAL_WORDS:
        return True
    marked = sum(1 for s in segments if not _MARKER.sub(" ", s.text).strip())
    return marked / len(segments) >= 0.6


def video_detail(
    store: Store, channel_slug: str, video_slug: str, track_key: str | None = None
) -> dict[str, Any] | None:
    found = _find_channel(store, channel_slug)
    if found is None:
        return None
    directory, meta = found
    registered = {str(v) for v in _dict(meta.get("videos")).values()}
    if video_slug not in registered:
        return None
    info = _dict(_read(store.video_dir(directory, video_slug) / "video.json"))
    tracks = _tracks(store, directory, video_slug)
    if not tracks:
        return None
    keys = [k for k, _ in tracks]
    selected = track_key if track_key in keys else keys[0]
    tdir = store.video_dir(directory, video_slug) / selected
    try:
        summary = Summary.from_dict(json.loads(summary_json_path(tdir).read_text("utf-8")))
        transcript = Transcript.from_dict(json.loads(transcript_path(tdir).read_text("utf-8")))
    except (OSError, ValueError, KeyError, TypeError):
        return None

    seg_cids: dict[int, list[str]] = {}

    def enrich(point, section: str, index: int) -> dict:
        links = point_links(transcript, point)
        groups = point_link_groups(transcript, point)
        out = []
        for j, ((label, seconds, url), group) in enumerate(zip(links, groups, strict=False)):
            cid = f"cit-{section}{index}-{j}"
            for seg in group:
                seg_cids.setdefault(seg.id, []).append(cid)
            out.append(
                {
                    "label": label,
                    "seconds": seconds,
                    "url": url,
                    "cid": cid,
                    "segment_id": group[0].id,
                }
            )
        return {"text": point.text, "links": out}

    overview = [enrich(p, "o", i) for i, p in enumerate(summary.overview)]
    key_points = [enrich(p, "k", i) for i, p in enumerate(summary.key_points)]
    examples = [enrich(p, "e", i) for i, p in enumerate(summary.examples)]

    cited = {
        sid
        for p in (*summary.overview, *summary.key_points, *summary.examples)
        for sid in p.segment_ids
    }
    ids = {s.id for s in transcript.segments}
    cited &= ids
    video_id = info.get("video_id") or transcript.video_id
    url = info.get("url") or transcript.url
    words = len(summary.central_idea.split()) + sum(
        len(p.text.split()) for p in (*summary.overview, *summary.key_points, *summary.examples)
    )
    duration = info["duration"] if isinstance(info.get("duration"), int) else None
    stored = labels_mod.read_labels(store, directory, video_slug)
    label_data = (
        {
            "category": stored.category,
            "category_slug": category_slug(stored.category) if stored.category else None,
            "tags": stored.tags,
            "source": stored.source,
            "channel_fit": stored.channel_fit,
            "reason": stored.reason,
        }
        if stored is not None and (stored.category or stored.tags)
        else None
    )
    return {
        "labels": label_data,
        "channel_slug": directory.name,
        "channel_name": meta.get("name") or directory.name,
        "slug": video_slug,
        "video_id": video_id,
        "title": info.get("title") or transcript.title,
        "url": url,
        "date_label": format_date(info.get("upload_date")),
        "duration": format_timestamp(int(info["duration"]) * 1000)
        if isinstance(info.get("duration"), int)
        else None,
        "duration_label": _short_duration(duration),
        "read_minutes": max(1, math.ceil(words / READ_WPM)),
        "tracks": [
            {
                "key": k,
                "lang": k.rsplit("-", 1)[0],
                "auto": k.endswith("-auto"),
                "label": subtitle_label(k.rsplit("-", 1)[0], k.endswith("-auto")),
            }
            for k in keys
        ],
        "track": selected,
        "lang": transcript.lang,
        "subtitle_label": subtitle_label(transcript.lang, transcript.origin == "auto"),
        "auto": transcript.origin == "auto",
        "legacy": not summary.overview,
        "central_idea": summary.central_idea,
        "origin": transcript.origin,
        "overview": overview,
        "key_points": key_points,
        "examples": examples,
        "cited": cited,
        "insufficient": insufficient_verbal_content(transcript.segments),
        "blocks": transcript_blocks(transcript.segments, cited, seg_cids, url),
    }


def recent_summaries(store: Store, n: int = 8) -> list[dict[str, Any]]:
    candidates = []
    for directory, meta in store.channels():
        for vslug in {str(v) for v in _dict(meta.get("videos")).values()}:
            tracks = _tracks(store, directory, vslug)
            if tracks:
                candidates.append((tracks[0][1], directory, meta, vslug, tracks[0][0]))
    candidates.sort(key=lambda c: -c[0])
    out = []
    for mtime, directory, meta, vslug, key in candidates[:n]:
        vdir = store.video_dir(directory, vslug)
        info = _dict(_read(vdir / "video.json"))
        summary = _dict(_read(summary_json_path(vdir / key)))
        video_ids = {str(v): str(k) for k, v in _dict(meta.get("videos")).items()}
        out.append(
            {
                "video_id": info.get("video_id") or video_ids.get(vslug),
                "channel_slug": directory.name,
                "channel_name": meta.get("name") or directory.name,
                "slug": vslug,
                "title": info.get("title") or vslug,
                "central_idea": summary.get("central_idea"),
                "date_label": format_date(info.get("upload_date")),
                "summarized_label": fecha(datetime.fromtimestamp(mtime)),
                "mtime": mtime,
            }
        )
    return out


def _norm(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    return re.sub(r"\s+", " ", "".join(c for c in decomposed if not unicodedata.combining(c)))


def _fold(text: str) -> tuple[str, list[int]]:
    """Texto sin mayúsculas ni diacríticos y, por cada carácter, su índice en el original."""
    out: list[str] = []
    index: list[int] = []
    for i, ch in enumerate(text):
        for c in unicodedata.normalize("NFKD", ch.casefold()):
            if not unicodedata.combining(c):
                out.append(c)
                index.append(i)
    return "".join(out), index


def _find_all(text: str, needle: str) -> list[tuple[int, int]]:
    """Rangos (inicio, fin) en `text` original de cada aparición de `needle` (ya normalizada)."""
    folded, index = _fold(text)
    spans = []
    pos = folded.find(needle)
    while pos != -1:
        end = pos + len(needle)
        spans.append((index[pos], index[end - 1] + 1))
        pos = folded.find(needle, end)
    return spans


# Texto de síntesis por summary.json: {ruta: (mtime, texto)}; se invalida por mtime.
_TEXT_CACHE: dict[str, tuple[float, str]] = {}
SNIPPET_CHARS = 160
# Orden de relevancia: menor = mejor.
_RANK = {"título": 0, "etiqueta": 1, "categoría": 1, "canal": 2, "síntesis": 3}
MATCH_ORDER = ("título", "canal", "categoría", "etiqueta", "síntesis")


def synthesis_text(store: Store, channel_slug: str, video_slug: str) -> str:
    """Texto de la síntesis (idea central, resumen, puntos, ejemplos) de la pista más reciente."""
    found = _find_channel(store, channel_slug)
    if found is None or not video_slug:
        return ""
    tracks = _tracks(store, found[0], video_slug)
    if not tracks:
        return ""
    path = summary_json_path(store.video_dir(found[0], video_slug) / tracks[0][0])
    cached = _TEXT_CACHE.get(str(path))
    if cached and cached[0] == tracks[0][1]:
        return cached[1]
    data = _dict(_read(path))
    parts = [str(data.get("central_idea") or "")]
    for key in ("overview", "key_points", "examples"):
        for point in data.get(key) or []:
            parts.append(str(_dict(point).get("text") or ""))
    text = re.sub(r"\s+", " ", " ".join(p for p in parts if p)).strip()
    _TEXT_CACHE[str(path)] = (tracks[0][1], text)
    return text


def _snippet(text: str, spans: list[tuple[int, int]]) -> tuple[str, list[list[int]]]:
    """Fragmento de ~SNIPPET_CHARS alrededor de la primera aparición, con offsets a resaltar."""
    first = spans[0][0]
    start = max(0, first - SNIPPET_CHARS // 3)
    end = min(len(text), start + SNIPPET_CHARS)
    start = max(0, min(start, end - SNIPPET_CHARS))
    if start > 0 and (cut := text.find(" ", start, first)) != -1:
        start = cut + 1
    if end < len(text) and (cut := text.rfind(" ", max(first, end - 20), end)) != -1:
        end = cut
    prefix = "…" if start > 0 else ""
    snippet = prefix + text[start:end] + ("…" if end < len(text) else "")
    marks = [
        [s - start + len(prefix), min(e, end) - start + len(prefix)]
        for s, e in spans
        if s >= start and s < end
    ]
    return snippet, marks


def _match_row(row: dict, needle: str, text: str | None = None) -> dict | None:
    """Fila anotada con match/snippet/rank si encaja con `needle` (ya normalizada)."""
    fields = {
        "título": [row["title"]],
        "canal": [row.get("channel_name") or ""],
        "categoría": [row.get("category") or ""],
        "etiqueta": list(row.get("tags", [])),
    }
    match = [name for name, vals in fields.items() if any(needle in _norm(v) for v in vals)]
    spans = _find_all(text, needle) if text else []
    if spans:
        match.append("síntesis")
    if not match:
        return None
    match.sort(key=MATCH_ORDER.index)
    out = {**row, "match": match, "rank": min(_RANK[m] for m in match)}
    out["snippet"], out["snippet_marks"] = _snippet(text, spans) if spans else (None, [])
    return out


def matches(row: dict, q: str) -> bool:
    """La fila encaja con la búsqueda si q aparece en título, canal, categoría o etiqueta."""
    needle = _norm(q.strip())
    return bool(needle) and _match_row(row, needle) is not None


def search_rows(store: Store, rows: list[dict], q: str) -> list[dict]:
    """Filas que encajan con q (título, canal, categoría, etiquetas o síntesis), por relevancia.

    Cada resultado añade: match (lista entre "título", "canal", "categoría", "etiqueta",
    "síntesis"), rank (0 título, 1 etiqueta/categoría, 2 canal, 3 síntesis), snippet (texto
    plano de la síntesis o None) y snippet_marks ([[inicio, fin], ...] dentro del snippet).
    """
    needle = _norm(q.strip())
    if not needle:
        return []
    hits = []
    for row in rows:
        text = synthesis_text(store, row["channel_slug"], row["slug"]) if row.get("slug") else ""
        hit = _match_row(row, needle, text)
        if hit:
            hits.append(hit)
    hits.sort(key=lambda r: (r["rank"], _sort_key(r)))
    return hits


def search(store: Store, q: str, limit: int = 50) -> list[dict[str, Any]]:
    return search_rows(store, _all_rows(store), q)[:limit]


def _all_rows(store: Store) -> list[dict[str, Any]]:
    rows = []
    for directory, _ in store.channels():
        data = channel_videos(store, directory.name)
        for row in data["videos"] if data else []:
            rows.append({**row, "channel_slug": data["slug"], "channel_name": data["name"]})
    return rows


def list_categories(store: Store) -> list[dict[str, Any]]:
    """Categorías con vídeos: [{name, slug, count}] por recuento desc y nombre."""
    out = [
        {"name": name, "slug": category_slug(name), "count": count}
        for name, count in labels_mod.category_counts(store).items()
    ]
    out.sort(key=lambda c: (-c["count"], c["name"].lower()))
    return out


def list_tags(store: Store, limit: int | None = None) -> list[dict[str, Any]]:
    """Etiquetas con recuento: [{tag, count}] por recuento desc."""
    vocab = labels_mod.tag_vocabulary(store, limit if limit is not None else 10**6)
    return [{"tag": tag, "count": count} for tag, count in vocab]


def videos_by(
    store: Store, category: str | None = None, tag: str | None = None, limit: int | None = None
) -> list[dict[str, Any]]:
    """Vídeos de todos los canales filtrados por categoría (por slug) y/o etiqueta."""
    wanted_cat = category_slug(category) if category and category.strip() else None
    wanted_tag = _tag_key(tag) if tag and tag.strip() else None
    out = []
    for row in _all_rows(store):
        if wanted_cat and row["category_slug"] != wanted_cat:
            continue
        if wanted_tag and wanted_tag not in {_tag_key(t) for t in row["tags"]}:
            continue
        out.append(row)
    out.sort(key=_sort_key)
    return out[:limit] if limit else out


def category_name(store: Store, slug: str) -> str | None:
    for item in list_categories(store):
        if item["slug"] == category_slug(slug):
            return item["name"]
    return None


def channel_profile(store: Store, slug: str) -> ChannelProfile | None:
    found = _find_channel(store, slug)
    if found is None:
        return None
    return labels_mod.channel_profile(store, found[0])
