"""Parseo y validación de URLs de YouTube (vídeo y canal)."""

from __future__ import annotations

from typing import Literal

from algrano.models import ChannelRef, VideoRef


def canonical_video_url(video_id: str) -> str:
    """https://www.youtube.com/watch?v=<id>"""
    raise NotImplementedError


def parse_video_url(url: str) -> VideoRef:
    """Acepta http/https, hosts youtube.com, www., m., music. y youtu.be; formas
    watch?v=, youtu.be/<id>, /shorts/<id>, /live/<id>, /embed/<id>. Ignora list=, t=, etc.
    Valida el ID (11 chars [A-Za-z0-9_-]). Lanza InvalidURLError si no encaja."""
    raise NotImplementedError


def parse_channel_url(url: str) -> ChannelRef:
    """Acepta https://www.youtube.com/@handle[/videos|/shorts|/streams|...] y
    /channel/<UC + 22 chars>[/...]. Devuelve la URL normalizada sin sufijo de pestaña.
    Lanza InvalidURLError si no encaja."""
    raise NotImplementedError


def classify_url(url: str) -> Literal["video", "channel"]:
    """'video' o 'channel'; InvalidURLError si no es ninguno."""
    raise NotImplementedError


def timestamp_url(canonical_url: str, start_ms: int) -> str:
    """Enlace al segundo de inicio (floor de start_ms/1000): '<canonical>&t=<s>s'."""
    raise NotImplementedError
