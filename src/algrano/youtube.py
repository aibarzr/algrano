"""Acceso a YouTube mediante la API Python de yt-dlp."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from algrano.models import Track, VideoMeta

InfoExtractor = Callable[[str], dict[str, Any]]  # url -> info dict (sin descargar)
Fetcher = Callable[[str], bytes]  # url -> bytes


def default_extract_info(url: str) -> dict[str, Any]:
    """yt_dlp.YoutubeDL({'quiet','no_warnings','skip_download'}).extract_info(url, download=False).
    Traduce DownloadError a VideoError."""
    raise NotImplementedError


def default_fetch(url: str) -> bytes:
    """Descarga los subtítulos con yt-dlp (YoutubeDL.urlopen) para reutilizar cabeceras/cookies.
    Traduce errores a VideoError."""
    raise NotImplementedError


def meta_from_info(info: dict[str, Any]) -> VideoMeta:
    """Construye VideoMeta: id, title, url canónica, channel_id, channel (o uploader),
    upload_date, duration. tracks: de info['subtitles'] (origin manual) e
    info['automatic_captions'] (origin auto), solo entradas con ext == 'json3'.
    En automatic_captions ignorar las pistas traducidas automáticamente (claves con '-orig'
    se tratan como el idioma original sin el sufijo; descartar las que YouTube marca como
    traducción: entradas cuya url contiene 'tlang=')."""
    raise NotImplementedError


def select_track(meta: VideoMeta, lang: str | None) -> Track:
    """Si lang: idiomas candidatos [lang]; si no: ['es', 'en'].
    Para cada candidato en orden: pista manual exacta, manual regional (lang-XX), auto exacta,
    auto regional. Lanza NoSubtitlesError(mensaje, available_langs=sorted(set(lang de tracks)))."""
    raise NotImplementedError


class YouTube:
    def __init__(
        self,
        extract_info: InfoExtractor = default_extract_info,
        fetch: Fetcher = default_fetch,
    ) -> None:
        self.extract_info = extract_info
        self.fetch = fetch

    def video_meta(self, url: str) -> VideoMeta:
        raise NotImplementedError

    def download_track(self, track: Track) -> bytes:
        raise NotImplementedError
