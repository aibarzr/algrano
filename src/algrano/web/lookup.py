"""Consultas de solo lectura a la biblioteca para la interfaz de trabajos (sin red)."""

from __future__ import annotations

from typing import Any

from algrano.models import AlgranoError
from algrano.storage import Store, catalog_path, read_json
from algrano.urls import parse_channel_url, parse_video_url
from algrano.web import library


def find_video_info(store: Store, url: str) -> dict[str, Any] | None:
    """Vídeo ya resumido en la biblioteca: {title, channel, href} o None."""
    try:
        ref = parse_video_url(url)
    except AlgranoError:
        return None
    found = store.find_video(ref.video_id)
    if found is None:
        return None
    directory, slug = found
    if not store.visible_summary_path(directory, slug).is_file():
        return None
    info = read_json(store.video_dir(directory, slug) / "video.json")
    title = info.get("title") if isinstance(info, dict) else None
    return {
        "title": title or slug,
        "channel": directory.name,
        "href": f"/c/{directory.name}/{slug}",
    }


def _match_channel(store: Store, url: str):
    try:
        ref = parse_channel_url(url)
    except AlgranoError:
        return None
    wanted = ref.url.rstrip("/").lower()
    for directory, meta in store.channels():
        catalog = read_json(catalog_path(directory))
        catalog = catalog if isinstance(catalog, dict) else {}
        known = {str(catalog.get("channel_url") or "").rstrip("/").lower()}
        if meta.get("channel_id"):
            known.add(f"https://www.youtube.com/channel/{meta['channel_id']}".lower())
        if wanted in known:
            return directory, meta
    return None


def find_channel_info(store: Store, url: str) -> dict[str, Any] | None:
    """Canal ya en la biblioteca: {name, slug, href, pending, total} o None."""
    found = _match_channel(store, url)
    if found is None:
        return None
    directory, meta = found
    data = library.channel_videos(store, directory.name) or {}
    counts = data.get("counts", {})
    return {
        "name": meta.get("name") or directory.name,
        "slug": directory.name,
        "href": f"/c/{directory.name}",
        "pending": counts.get("pending", 0),
        "total": data.get("total", 0),
        "to_process": data.get("total", 0) - counts.get("summarized", 0),
    }


def video_title(store: Store, url: str) -> str | None:
    info = find_video_info(store, url)
    return info["title"] if info else None


def channel_name(store: Store, url: str) -> str | None:
    found = _match_channel(store, url)
    return (found[1].get("name") or found[0].name) if found else None
