"""Reclasificación de vídeos ya resumidos (biblioteca, canal o vídeo). Compartido por CLI y web."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from algrano import labels as labels_mod
from algrano.config import LabelSettings
from algrano.harnesses import LLM
from algrano.index import write_index
from algrano.models import AlgranoError, ProviderUnavailableError
from algrano.storage import Store, catalog_path, read_json, write_json

Log = Callable[[str], None]


@dataclass
class RelabelResult:
    counts: dict[str, int] = field(
        default_factory=lambda: {"clasificados": 0, "omitidos": 0, "manuales": 0, "fallidos": 0}
    )
    stopped_by_provider: bool = False
    error: str | None = None

    def summary_line(self) -> str:
        c = self.counts
        return (
            f"Clasificados: {c['clasificados']} · Omitidos: {c['omitidos']}"
            f" · Manuales conservados: {c['manuales']} · Fallidos: {c['fallidos']}"
        )


def select_channels(store: Store, slug: str | None) -> list[tuple[Path, dict]]:
    channels = store.channels()
    if slug is None:
        return channels
    chosen = [(d, m) for d, m in channels if slug in (d.name, m.get("slug"))]
    if not chosen:
        raise AlgranoError(f"No existe el canal {slug!r} en {store.root}.")
    return chosen


def chronological(store: Store, channel_dir: Path, meta: dict) -> list[tuple[str, str]]:
    """(video_id, slug) con resumen, por fecha de subida ascendente y sin fecha al final."""
    videos = meta.get("videos")
    items = []
    for video_id, slug in videos.items() if isinstance(videos, dict) else []:
        slug = str(slug)
        if not store.summary_tracks(channel_dir, slug):
            continue
        try:
            info = read_json(store.video_dir(channel_dir, slug) / "video.json")
        except (OSError, ValueError):
            info = None
        date = info.get("upload_date") if isinstance(info, dict) else None
        date = date if isinstance(date, str) and date else None
        items.append((date is None, date or "", slug, str(video_id)))
    items.sort()
    return [(video_id, slug) for _, _, slug, video_id in items]


def _load_catalog(channel_dir: Path) -> dict | None:
    try:
        catalog = read_json(catalog_path(channel_dir))
    except (OSError, ValueError):
        return None
    if not isinstance(catalog, dict) or not isinstance(catalog.get("videos"), dict):
        return None
    return catalog


def relabel(
    store: Store,
    settings_labels: LabelSettings,
    llm: LLM,
    *,
    channel: str | None = None,
    video: str | None = None,
    only_pending: bool = False,
    force: bool = False,
    log: Log = lambda _m: None,
) -> RelabelResult:
    """Clasifica de nuevo los vídeos con resumen, en orden cronológico por canal.

    `video` (slug) exige `channel`. Las etiquetas manuales se conservan salvo con `force`.
    Actualiza catalog.json e _indice.md de cada canal tocado, también si se interrumpe.
    Lanza AlgranoError si el canal o el vídeo no existen; KeyboardInterrupt se propaga."""
    if video is not None and channel is None:
        raise AlgranoError("Para reclasificar un vídeo hay que indicar su canal.")
    result = RelabelResult()
    channels = select_channels(store, channel)
    for channel_dir, meta in channels:
        items = chronological(store, channel_dir, meta)
        if video is not None:
            items = [(vid, slug) for vid, slug in items if slug == video]
            if not items:
                raise AlgranoError(f"No existe un vídeo resumido {video!r} en el canal.")
        catalog = _load_catalog(channel_dir)
        by_slug = {}
        if catalog is not None:
            by_slug = {
                Path(str(v.get("summary_file"))).stem: v
                for v in catalog["videos"].values()
                if isinstance(v, dict) and v.get("summary_file")
            }
        log(f"Canal: {meta.get('name') or channel_dir.name}")
        try:
            for video_id, slug in items:
                existing = labels_mod.read_labels(store, channel_dir, slug)
                if existing is not None and only_pending:
                    result.counts["omitidos"] += 1
                    continue
                if existing is not None and existing.source == "manual" and not force:
                    log(f"{slug}: etiquetas manuales, se conservan")
                    result.counts["manuales"] += 1
                    continue
                log(slug)
                try:
                    labels = labels_mod.label_video(
                        store,
                        settings_labels,
                        channel_dir,
                        slug,
                        llm,
                        refresh=True,
                        force=force,
                        log=log,
                    )
                except ProviderUnavailableError as exc:
                    log(f"Proveedor no disponible; se detiene: {exc}")
                    result.stopped_by_provider = True
                    result.error = str(exc)
                    break
                if labels is None:
                    result.counts["fallidos"] += 1
                    continue
                result.counts["clasificados"] += 1
                item = catalog["videos"].get(video_id) if catalog is not None else None
                if item is None:
                    item = by_slug.get(slug)
                if item is not None:
                    item["category"] = labels.category
                    item["tags"] = list(labels.tags)
        finally:
            if catalog is not None:
                write_json(catalog_path(channel_dir), catalog)
                write_index(
                    channel_dir,
                    str(catalog.get("channel_name") or meta.get("name") or channel_dir.name),
                    catalog,
                    profile=labels_mod.channel_profile(store, channel_dir),
                )
        if result.stopped_by_provider:
            break
    return result
