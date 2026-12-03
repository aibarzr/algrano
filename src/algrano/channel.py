"""Procesamiento de un canal completo: enumeración, selección, catálogo y reanudación."""

from __future__ import annotations

import re
from collections.abc import Callable, Collection
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yt_dlp
from yt_dlp.utils import DownloadError, ExtractorError

from algrano import pipeline
from algrano.config import LabelSettings
from algrano.harnesses import LLM
from algrano.index import write_index
from algrano.labels import channel_profile, label_video, read_labels
from algrano.models import (
    AlgranoError,
    Labels,
    NoSubtitlesError,
    ProviderUnavailableError,
    VideoError,
)
from algrano.pipeline import Log
from algrano.storage import Store, catalog_path, read_json, write_json
from algrano.urls import canonical_video_url, parse_channel_url
from algrano.youtube import YouTube

TABS = ("videos", "shorts", "streams")
# Emisiones en curso, estrenos pendientes y directos recién terminados aún sin procesar.
SKIPPED_LIVE_STATUSES = frozenset({"is_live", "is_upcoming", "post_live"})
_VIDEO_ID_RE = re.compile(r"[A-Za-z0-9_-]{11}")

TabExtractor = Callable[[str], dict[str, Any]]  # url de pestaña -> info plana


@dataclass(frozen=True)
class ChannelEntry:
    video_id: str
    title: str
    url: str
    upload_date: str | None  # "YYYYMMDD"
    order: int  # posición de enumeración


@dataclass
class ChannelListing:
    channel_id: str
    channel_name: str
    channel_url: str
    entries: list[ChannelEntry] = field(default_factory=list)


@dataclass
class ChannelRunResult:
    summarized: int = 0
    no_subtitles: int = 0
    failed: int = 0
    pending: int = 0
    stopped_by_provider: bool = False
    index_path: Path | None = None
    catalog_path: Path | None = None


# --------------------------------------------------------------------------- enumeración


def _reason(exc: Exception) -> str:
    text = str(exc).strip()
    if text.startswith("ERROR:"):
        text = text[len("ERROR:") :].strip()
    return text or exc.__class__.__name__


def default_extract_tab(url: str) -> dict[str, Any]:
    """Enumeración plana de una pestaña. 'approximate_date' hace que yt-dlp rellene
    'timestamp' (precisión de día) también en modo plano."""
    opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": "in_playlist",
        "skip_download": True,
        "extractor_args": {"youtubetab": {"approximate_date": [""]}},
    }
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except (DownloadError, ExtractorError) as exc:
        raise VideoError(f"No se pudo enumerar el canal: {_reason(exc)}") from exc
    if not isinstance(info, dict):
        raise VideoError("No se pudo enumerar el canal: respuesta vacía.")
    return info


def _entry_date(raw: dict[str, Any]) -> str | None:
    date = raw.get("upload_date")
    if isinstance(date, str) and re.fullmatch(r"\d{8}", date):
        return date
    for key in ("timestamp", "release_timestamp"):
        value = raw.get(key)
        if isinstance(value, int | float):
            try:
                return datetime.fromtimestamp(value, UTC).strftime("%Y%m%d")
            except (OverflowError, OSError, ValueError):
                continue
    return None


def list_channel_videos(
    channel_url: str, extract_info: TabExtractor = default_extract_tab
) -> ChannelListing:
    """Enumera /videos, /shorts y /streams. Una pestaña inexistente no es fatal; si ninguna
    responde, se lanza VideoError (canal inexistente)."""
    base = parse_channel_url(channel_url).url
    channel_id: str | None = None
    channel_name: str | None = None
    entries: list[ChannelEntry] = []
    seen: set[str] = set()
    errors: list[VideoError] = []
    answered = False

    for tab in TABS:
        try:
            info = extract_info(f"{base}/{tab}")
        except VideoError as exc:
            errors.append(exc)
            continue
        answered = True
        channel_id = channel_id or info.get("channel_id")
        channel_name = channel_name or info.get("channel") or info.get("uploader")
        for raw in info.get("entries") or []:
            if not isinstance(raw, dict):
                continue
            video_id = raw.get("id")
            if (
                not isinstance(video_id, str)
                or not _VIDEO_ID_RE.fullmatch(video_id)
                or video_id in seen
                or raw.get("live_status") in SKIPPED_LIVE_STATUSES
            ):
                continue
            seen.add(video_id)
            entries.append(
                ChannelEntry(
                    video_id=video_id,
                    title=raw.get("title") or video_id,
                    url=canonical_video_url(video_id),
                    upload_date=_entry_date(raw),
                    order=len(entries),
                )
            )

    if not answered:
        detail = _reason(errors[0]) if errors else "sin respuesta"
        raise VideoError(f"No se pudo acceder al canal {base}: {detail}")
    if not channel_id:
        raise VideoError(f"La información del canal {base} no incluye su ID.")
    return ChannelListing(
        channel_id=channel_id,
        channel_name=channel_name or channel_id,
        channel_url=base,
        entries=entries,
    )


# --------------------------------------------------------------------------- selección


def select_entries(
    entries: list[ChannelEntry],
    limit: int | None,
    needs_processing: Callable[[ChannelEntry], bool] | None = None,
) -> list[ChannelEntry]:
    """Sin límite, todas en orden de enumeración. Con límite, como máximo N vídeos que
    necesitan procesarse (según `needs_processing`; todos si es None), los más recientes
    primero (fecha descendente, sin fecha al final, orden estable entre iguales)."""
    if limit is None:
        return list(entries)
    dated = sorted((e for e in entries if e.upload_date), key=lambda e: e.upload_date, reverse=True)
    undated = [e for e in entries if not e.upload_date]
    ordered = dated + undated
    if needs_processing is not None:
        ordered = [e for e in ordered if needs_processing(e)]
    return ordered[:limit]


# --------------------------------------------------------------------------- catálogo


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _load_catalog(path: Path) -> dict[str, Any]:
    try:
        data = read_json(path)
    except ValueError:
        data = None
    if not isinstance(data, dict) or not isinstance(data.get("videos"), dict):
        return {"videos": {}}
    return data


def _merge(catalog: dict[str, Any], entries: list[ChannelEntry]) -> None:
    videos: dict[str, dict[str, Any]] = catalog["videos"]
    for entry in entries:
        known = videos.get(entry.video_id)
        if known is None:
            videos[entry.video_id] = {
                "video_id": entry.video_id,
                "title": entry.title,
                "url": entry.url,
                "upload_date": entry.upload_date,
                "order": entry.order,
                "status": "pending",
                "reason": None,
                "summary_file": None,
                "central_idea": None,
                "updated_at": _now(),
            }
        else:
            # El listado plano puede traer títulos traducidos; tras procesar el vídeo se
            # conserva el título original de sus metadatos.
            if not known.get("title_from_video"):
                known["title"] = entry.title
            known["order"] = entry.order
            if entry.upload_date and not known.get("title_from_video"):
                known["upload_date"] = entry.upload_date


def _adopt_video_metadata(
    item: dict[str, Any], store: Store, channel_dir: Path, video_slug: str
) -> bool:
    """Toma título original y fecha exacta de video.json si el catálogo aún no los tiene."""
    if item.get("title_from_video"):
        return False
    data = read_json(store.video_dir(channel_dir, video_slug) / "video.json")
    if not isinstance(data, dict) or not data.get("title"):
        return False
    item["title"] = data["title"]
    if data.get("upload_date"):
        item["upload_date"] = data["upload_date"]
    item["title_from_video"] = True
    return True


def _set(item: dict[str, Any], status: str, reason: str | None = None, **extra: Any) -> None:
    item.update(
        status=status,
        reason=reason,
        summary_file=extra.get("summary_file"),
        central_idea=extra.get("central_idea"),
        updated_at=_now(),
    )
    if "category" in extra or "tags" in extra:
        item["category"] = extra.get("category")
        item["tags"] = list(extra.get("tags") or [])


def _apply_labels(item: dict[str, Any], labels: Labels | None) -> bool:
    """Copia categoría y etiquetas al catálogo; True si cambió algo."""
    if labels is None:
        return False
    before = (item.get("category"), item.get("tags"))
    item["category"] = labels.category
    item["tags"] = list(labels.tags)
    return before != (item["category"], item["tags"])


# --------------------------------------------------------------------------- ejecución


def process_channel(
    url: str,
    *,
    store: Store,
    youtube: YouTube,
    llm: LLM,
    lang: str | None = None,
    refresh_summary: bool = False,
    labels_settings: LabelSettings | None = None,
    refresh_labels: bool = False,
    limit: int | None = None,
    video_ids: Collection[str] | None = None,
    log: Log = lambda _m: None,
    list_videos: Callable[[str], ChannelListing] = list_channel_videos,
    process: Callable[..., Any] = pipeline.process_video,
) -> ChannelRunResult:
    log("Enumerando vídeos del canal…")
    listing = list_videos(url)
    channel_dir = store.channel_dir(listing.channel_id, listing.channel_name)
    cpath = catalog_path(channel_dir)

    catalog = _load_catalog(cpath)
    catalog.update(
        channel_id=listing.channel_id,
        channel_name=listing.channel_name,
        channel_url=listing.channel_url,
    )
    _merge(catalog, listing.entries)
    videos: dict[str, dict[str, Any]] = catalog["videos"]

    def save() -> None:
        catalog["updated_at"] = _now()
        write_json(cpath, catalog)

    def finish() -> Path:
        save()
        profile = channel_profile(store, channel_dir)
        return write_index(channel_dir, listing.channel_name, catalog, profile=profile)

    def needs_processing(entry: ChannelEntry) -> bool:
        item = videos[entry.video_id]
        summary_file = item.get("summary_file")
        reusable = (
            item["status"] == "summarized"
            and summary_file
            and (channel_dir / summary_file).exists()
            and not refresh_summary
            and not refresh_labels
        )
        return not reusable

    candidates = listing.entries
    if video_ids:
        wanted = set(video_ids)
        candidates = [e for e in candidates if e.video_id in wanted]
    selected = select_entries(candidates, limit, needs_processing)
    if video_ids:
        log(
            f"{len(listing.entries)} vídeos en el canal; "
            f"se procesarán {len(selected)} seleccionados."
        )
    elif limit is None:
        log(f"{len(listing.entries)} vídeos en el canal; se procesarán {len(selected)}.")
    else:
        log(
            f"{len(listing.entries)} vídeos en el canal; se procesarán {len(selected)} "
            f"pendientes (máximo {limit})."
        )
    result = ChannelRunResult(catalog_path=cpath)
    save()

    try:
        for position, entry in enumerate(selected, 1):
            item = videos[entry.video_id]
            prefix = f"[{position}/{len(selected)}] {entry.title}"
            summary_file = item.get("summary_file")
            if (
                item["status"] == "summarized"
                and summary_file
                and (channel_dir / summary_file).exists()
                and not refresh_summary
            ):
                log(f"{prefix} (resumen existente, se reutiliza)")
                video_slug = Path(summary_file).stem
                changed = _adopt_video_metadata(item, store, channel_dir, video_slug)
                try:
                    if labels_settings is not None and labels_settings.enabled:
                        labels = label_video(
                            store,
                            labels_settings,
                            channel_dir,
                            video_slug,
                            llm,
                            refresh=refresh_labels,
                            log=log,
                        )
                    else:
                        labels = read_labels(store, channel_dir, video_slug)
                except ProviderUnavailableError as exc:
                    save()
                    log(f"Proveedor no disponible; se detiene el lote: {exc}")
                    result.stopped_by_provider = True
                    break
                changed = _apply_labels(item, labels) or changed
                if changed:
                    save()
                continue
            log(prefix)
            try:
                outcome = process(
                    entry.url,
                    store=store,
                    youtube=youtube,
                    llm=llm,
                    lang=lang,
                    refresh_summary=refresh_summary,
                    labels_settings=labels_settings,
                    refresh_labels=refresh_labels,
                    log=log,
                )
                _set(
                    item,
                    "summarized",
                    summary_file=Path(outcome.summary_path).name,
                    central_idea=outcome.central_idea,
                    category=getattr(outcome, "category", None),
                    tags=getattr(outcome, "tags", None),
                )
                if outcome.title:
                    item["title"] = outcome.title
                    item["title_from_video"] = True
                if outcome.upload_date:
                    item["upload_date"] = outcome.upload_date
            except ProviderUnavailableError as exc:
                _set(item, "pending", str(exc))
                save()
                log(f"Proveedor no disponible; se detiene el lote: {exc}")
                result.stopped_by_provider = True
                break
            except NoSubtitlesError as exc:
                _set(item, "no_subtitles", str(exc))
                log(f"Sin subtítulos: {exc}")
            except AlgranoError as exc:
                _set(item, "failed", str(exc))
                log(f"Error: {exc}")
            save()
    except KeyboardInterrupt:
        finish()
        raise

    result.index_path = finish()
    for entry in selected:
        status = videos[entry.video_id]["status"]
        setattr(result, status, getattr(result, status) + 1)
    return result
