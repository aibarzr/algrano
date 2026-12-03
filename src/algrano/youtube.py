"""Acceso a YouTube mediante la API Python de yt-dlp."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

import yt_dlp
from yt_dlp.utils import DownloadError, ExtractorError

from algrano.models import NoSubtitlesError, Track, VideoError, VideoMeta
from algrano.urls import canonical_video_url

InfoExtractor = Callable[[str], dict[str, Any]]  # url -> info dict (sin descargar)
Fetcher = Callable[[str], bytes]  # url -> bytes

_BASE_OPTS: dict[str, Any] = {"quiet": True, "no_warnings": True}


def _reason(exc: Exception) -> str:
    text = str(exc).strip()
    if text.startswith("ERROR:"):
        text = text[len("ERROR:") :].strip()
    return text or exc.__class__.__name__


def default_extract_info(url: str) -> dict[str, Any]:
    """yt_dlp.YoutubeDL({'quiet','no_warnings','skip_download'}).extract_info(url, download=False).
    Traduce DownloadError a VideoError."""
    opts = {**_BASE_OPTS, "skip_download": True, "noplaylist": True}
    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(url, download=False)
    except (DownloadError, ExtractorError) as exc:
        raise VideoError(f"No se pudo obtener la información del vídeo: {_reason(exc)}") from exc
    if not isinstance(info, dict):
        raise VideoError("No se pudo obtener la información del vídeo: respuesta vacía.")
    return info


def default_fetch(url: str) -> bytes:
    """Descarga los subtítulos con yt-dlp (YoutubeDL.urlopen) para reutilizar cabeceras/cookies.
    Traduce errores a VideoError."""
    try:
        with yt_dlp.YoutubeDL(dict(_BASE_OPTS)) as ydl:
            return ydl.urlopen(url).read()
    except Exception as exc:
        raise VideoError(f"No se pudieron descargar los subtítulos: {_reason(exc)}") from exc


def _collect_tracks(captions: dict[str, Any] | None, origin: str, strip_orig: bool) -> list[Track]:
    tracks: list[Track] = []
    seen: set[tuple[str, str]] = set()
    for key, entries in (captions or {}).items():
        lang = key.removesuffix("-orig") if strip_orig else key
        for entry in entries or []:
            url = entry.get("url") or ""
            if entry.get("ext") != "json3" or not url:
                continue
            if strip_orig and "tlang=" in url:
                continue
            if (lang, origin) in seen:
                continue
            seen.add((lang, origin))
            tracks.append(Track(lang=lang, origin=origin, url=url, name=entry.get("name")))  # type: ignore[arg-type]
    return tracks


def meta_from_info(info: dict[str, Any]) -> VideoMeta:
    """Construye VideoMeta: id, title, url canónica, channel_id, channel (o uploader),
    upload_date, duration. tracks: de info['subtitles'] (origin manual) e
    info['automatic_captions'] (origin auto), solo entradas con ext == 'json3'.
    En automatic_captions ignorar las pistas traducidas automáticamente (claves con '-orig'
    se tratan como el idioma original sin el sufijo; descartar las que YouTube marca como
    traducción: entradas cuya url contiene 'tlang=')."""
    video_id = info.get("id")
    if not video_id:
        raise VideoError("La información del vídeo no incluye su identificador.")
    channel_id = info.get("channel_id")
    if not channel_id:
        raise VideoError("La información del vídeo no incluye el ID del canal.")
    channel_name = info.get("channel") or info.get("uploader") or channel_id
    duration = info.get("duration")
    tracks = _collect_tracks(info.get("subtitles"), "manual", strip_orig=False)
    tracks += _collect_tracks(info.get("automatic_captions"), "auto", strip_orig=True)
    return VideoMeta(
        video_id=video_id,
        title=info.get("title") or video_id,
        url=canonical_video_url(video_id),
        channel_id=channel_id,
        channel_name=channel_name,
        upload_date=info.get("upload_date"),
        duration=int(duration) if duration is not None else None,
        tracks=tracks,
    )


def select_track(meta: VideoMeta, lang: str | None, origin: str | None = None) -> Track:
    """Si lang: idiomas candidatos [lang]; si no: ['es', 'en'].
    Para cada candidato en orden: pista manual exacta, manual regional (lang-XX), auto exacta,
    auto regional. Con `origin` ("manual" | "auto") se prueba primero ese tipo de pista (y se cae
    en el otro si no existe). Lanza NoSubtitlesError(mensaje, available_langs=[idiomas])."""
    candidates = [lang] if lang else ["es", "en"]
    origins = ("auto", "manual") if origin == "auto" else ("manual", "auto")
    for candidate in candidates:
        for kind in origins:
            pool = [t for t in meta.tracks if t.origin == kind]
            for track in pool:
                if track.lang == candidate:
                    return track
            regional = sorted(
                (t for t in pool if t.lang.startswith(f"{candidate}-")), key=lambda t: t.lang
            )
            if regional:
                return regional[0]
    available = sorted({t.lang for t in meta.tracks})
    wanted = ", ".join(candidates)
    if available:
        msg = (
            f"No hay subtítulos compatibles ({wanted}) para este vídeo. "
            f"Idiomas disponibles: {', '.join(available)}."
        )
    else:
        msg = "El vídeo no tiene subtítulos."
    raise NoSubtitlesError(msg, available_langs=available)


class YouTube:
    def __init__(
        self,
        extract_info: InfoExtractor = default_extract_info,
        fetch: Fetcher = default_fetch,
    ) -> None:
        self.extract_info = extract_info
        self.fetch = fetch

    def video_meta(self, url: str) -> VideoMeta:
        return meta_from_info(self.extract_info(url))

    def download_track(self, track: Track) -> bytes:
        data = self.fetch(track.url)
        if not data:
            raise VideoError(f"La pista {track.key} se descargó vacía.")
        return data
