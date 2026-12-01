"""Parseo y validación de URLs de YouTube (vídeo y canal)."""

from __future__ import annotations

import re
from typing import Literal
from urllib.parse import parse_qs, urlsplit

from algrano.models import ChannelRef, InvalidURLError, VideoRef

_VIDEO_ID_RE = re.compile(r"[A-Za-z0-9_-]{11}")
_CHANNEL_ID_RE = re.compile(r"UC[A-Za-z0-9_-]{22}")
_HANDLE_RE = re.compile(r"[A-Za-z0-9._-]+")

_YOUTUBE_HOSTS = frozenset({"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"})
_SHORT_HOST = "youtu.be"
_VIDEO_PATH_PREFIXES = frozenset({"shorts", "live", "embed"})
_CHANNEL_TABS = frozenset(
    {
        "videos",
        "shorts",
        "streams",
        "featured",
        "live",
        "playlists",
        "community",
        "channels",
        "about",
        "releases",
        "podcasts",
        "courses",
        "store",
    }
)


def canonical_video_url(video_id: str) -> str:
    """https://www.youtube.com/watch?v=<id>"""
    return f"https://www.youtube.com/watch?v={video_id}"


def _split(url: str) -> tuple[str, list[str], dict[str, list[str]]]:
    """Devuelve (host, segmentos de ruta, query) o lanza InvalidURLError."""
    if not isinstance(url, str) or not url.strip():
        raise InvalidURLError("La URL está vacía.")
    parts = urlsplit(url.strip())
    if parts.scheme not in ("http", "https"):
        raise InvalidURLError("La URL debe empezar por http:// o https://.")
    host = (parts.hostname or "").lower()
    if not host:
        raise InvalidURLError("La URL no tiene un dominio válido.")
    segments = [s for s in parts.path.split("/") if s]
    return host, segments, parse_qs(parts.query)


def _check_playlist(segments: list[str]) -> None:
    if segments and segments[0] == "playlist":
        raise InvalidURLError(
            "Las listas de reproducción no son compatibles; usa una URL de vídeo o de canal."
        )


def _video_id(candidate: str | None, url: str) -> str:
    if candidate is None or not _VIDEO_ID_RE.fullmatch(candidate):
        raise InvalidURLError(f"El ID del vídeo no es válido en la URL: {url}")
    return candidate


def parse_video_url(url: str) -> VideoRef:
    """Acepta http/https, hosts youtube.com, www., m., music. y youtu.be; formas
    watch?v=, youtu.be/<id>, /shorts/<id>, /live/<id>, /embed/<id>. Ignora list=, t=, etc.
    Valida el ID (11 chars [A-Za-z0-9_-]). Lanza InvalidURLError si no encaja."""
    host, segments, query = _split(url)

    if host == _SHORT_HOST:
        if not segments:
            raise InvalidURLError(f"Falta el ID del vídeo en la URL: {url}")
        video_id = _video_id(segments[0], url)
    elif host in _YOUTUBE_HOSTS:
        _check_playlist(segments)
        if segments == ["watch"]:
            values = query.get("v")
            video_id = _video_id(values[0] if values else None, url)
        elif len(segments) == 2 and segments[0] in _VIDEO_PATH_PREFIXES:
            video_id = _video_id(segments[1], url)
        else:
            raise InvalidURLError(f"La URL no es de un vídeo de YouTube: {url}")
    else:
        raise InvalidURLError(f"El dominio no es de YouTube: {host}")

    return VideoRef(video_id=video_id, url=canonical_video_url(video_id))


def parse_channel_url(url: str) -> ChannelRef:
    """Acepta https://www.youtube.com/@handle[/videos|/shorts|/streams|...] y
    /channel/<UC + 22 chars>[/...]. Devuelve la URL normalizada sin sufijo de pestaña.
    Lanza InvalidURLError si no encaja."""
    host, segments, _ = _split(url)
    if host not in _YOUTUBE_HOSTS:
        raise InvalidURLError(f"El dominio no es de YouTube: {host}")
    _check_playlist(segments)

    if not segments:
        raise InvalidURLError(f"La URL no es de un canal de YouTube: {url}")

    head = segments[0]
    rest = segments[1:]
    if head.startswith("@"):
        handle = head[1:]
        if not _HANDLE_RE.fullmatch(handle):
            raise InvalidURLError(f"El nombre de canal (@handle) no es válido: {head}")
        if rest and (len(rest) != 1 or rest[0] not in _CHANNEL_TABS):
            raise InvalidURLError(f"La pestaña del canal no es válida en la URL: {url}")
        return ChannelRef(url=f"https://www.youtube.com/@{handle}", handle=handle)

    if head == "channel":
        if not rest or not _CHANNEL_ID_RE.fullmatch(rest[0]):
            raise InvalidURLError(f"El ID del canal no es válido en la URL: {url}")
        channel_id = rest[0]
        tail = rest[1:]
        if tail and (len(tail) != 1 or tail[0] not in _CHANNEL_TABS):
            raise InvalidURLError(f"La pestaña del canal no es válida en la URL: {url}")
        return ChannelRef(
            url=f"https://www.youtube.com/channel/{channel_id}", channel_id=channel_id
        )

    raise InvalidURLError(f"La URL no es de un canal de YouTube: {url}")


def classify_url(url: str) -> Literal["video", "channel"]:
    """'video' o 'channel'; InvalidURLError si no es ninguno."""
    try:
        parse_video_url(url)
        return "video"
    except InvalidURLError:
        pass
    try:
        parse_channel_url(url)
        return "channel"
    except InvalidURLError as error:
        # Los errores de esquema, dominio o playlist son más útiles tal cual.
        if str(error).startswith(("La URL debe", "El dominio", "Las listas")):
            raise
    raise InvalidURLError("La URL no es un vídeo ni un canal de YouTube reconocible.")


def timestamp_url(canonical_url: str, start_ms: int) -> str:
    """Enlace al segundo de inicio (floor de start_ms/1000): '<canonical>&t=<s>s'."""
    return f"{canonical_url}&t={max(start_ms, 0) // 1000}s"
