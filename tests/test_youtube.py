from __future__ import annotations

import pytest
import yt_dlp
from yt_dlp.utils import DownloadError

from algrano import youtube
from algrano.models import NoSubtitlesError, VideoError
from algrano.youtube import YouTube, meta_from_info, select_track

BASE = "https://www.youtube.com/api/timedtext?v=abc&lang="


def fmt(lang: str, ext: str = "json3", extra: str = "", name: str | None = None) -> dict:
    return {"ext": ext, "url": f"{BASE}{lang}{extra}", "name": name or lang}


def info(subtitles=None, auto=None, **over) -> dict:
    d = {
        "id": "jNQXAC9IVRw",
        "title": "Título",
        "channel": "Canal",
        "channel_id": "UCxxxxxxxxxxxxxxxxxxxxxx",
        "upload_date": "20050424",
        "duration": 19.0,
        "subtitles": subtitles or {},
        "automatic_captions": auto or {},
    }
    d.update(over)
    return d


def test_manual_spanish():
    meta = meta_from_info(info({"es": [fmt("es", "vtt"), fmt("es")]}))
    assert meta.url == "https://www.youtube.com/watch?v=jNQXAC9IVRw"
    assert meta.duration == 19
    t = select_track(meta, None)
    assert (t.lang, t.origin, t.key) == ("es", "manual", "es-manual")


def test_only_auto_english_with_orig_and_translations():
    auto = {
        "en-orig": [fmt("en", extra="&kind=asr")],
        "en": [fmt("en", extra="&kind=asr")],
        "fr": [fmt("en", extra="&kind=asr&tlang=fr")],
        "es": [fmt("en", extra="&kind=asr&tlang=es")],
    }
    meta = meta_from_info(info(auto=auto))
    assert [(t.lang, t.origin) for t in meta.tracks] == [("en", "auto")]
    t = select_track(meta, None)
    assert t.key == "en-auto"


def test_regional_manual():
    meta = meta_from_info(info({"es-419": [fmt("es-419")], "es-ES": [fmt("es-ES")]}))
    assert select_track(meta, None).lang == "es-419"


def test_no_tracks():
    meta = meta_from_info(info())
    with pytest.raises(NoSubtitlesError) as ei:
        select_track(meta, None)
    assert ei.value.available_langs == []
    assert "no tiene subtítulos" in str(ei.value)


def test_no_compatible_lists_available():
    meta = meta_from_info(info({"fr": [fmt("fr")], "de": [fmt("de")]}))
    with pytest.raises(NoSubtitlesError) as ei:
        select_track(meta, None)
    assert ei.value.available_langs == ["de", "fr"]
    assert "de, fr" in str(ei.value)


def test_lang_override():
    meta = meta_from_info(info({"es": [fmt("es")], "fr": [fmt("fr")]}))
    assert select_track(meta, "fr").lang == "fr"
    with pytest.raises(NoSubtitlesError):
        select_track(meta, "en")


def test_manual_preferred_over_auto():
    meta = meta_from_info(info({"en": [fmt("en")]}, {"es-orig": [fmt("es")]}))
    # es auto exacta vs en manual: el candidato es es primero
    assert select_track(meta, None).key == "es-auto"
    meta = meta_from_info(info({"es": [fmt("es")]}, {"es-orig": [fmt("es")]}))
    assert select_track(meta, None).key == "es-manual"
    assert {t.key for t in meta.tracks} == {"es-manual", "es-auto"}


def test_non_json3_ignored():
    meta = meta_from_info(info({"es": [fmt("es", "vtt"), fmt("es", "srv3")]}))
    assert meta.tracks == []


def test_missing_channel_id():
    with pytest.raises(VideoError):
        meta_from_info(info(channel_id=None))


def test_channel_falls_back_to_uploader():
    meta = meta_from_info(info(channel=None, uploader="Subidor"))
    assert meta.channel_name == "Subidor"


def test_youtube_class():
    yt = YouTube(extract_info=lambda url: info({"es": [fmt("es")]}), fetch=lambda url: b"{}")
    meta = yt.video_meta("x")
    assert yt.download_track(meta.tracks[0]) == b"{}"
    empty = YouTube(fetch=lambda url: b"")
    with pytest.raises(VideoError):
        empty.download_track(meta.tracks[0])


class _FakeYDL:
    def __init__(self, opts):
        self.opts = opts

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def extract_info(self, url, download=True):
        raise DownloadError("ERROR: Video unavailable")

    def urlopen(self, url):
        raise DownloadError("boom")


def test_default_extract_info_maps_errors(monkeypatch):
    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYDL)
    with pytest.raises(VideoError, match="Video unavailable"):
        youtube.default_extract_info("https://www.youtube.com/watch?v=jNQXAC9IVRw")


def test_default_fetch_maps_errors(monkeypatch):
    monkeypatch.setattr(yt_dlp, "YoutubeDL", _FakeYDL)
    with pytest.raises(VideoError, match="boom"):
        youtube.default_fetch("https://example.com/x")


def test_select_track_origin_preference():
    meta = meta_from_info(info({"es": [fmt("es")]}, {"es": [fmt("es", extra="&kind=asr")]}))
    assert select_track(meta, "es").key == "es-manual"
    assert select_track(meta, "es", "auto").key == "es-auto"
    assert select_track(meta, "es", "manual").key == "es-manual"
    only_auto = meta_from_info(info(auto={"es": [fmt("es", extra="&kind=asr")]}))
    assert select_track(only_auto, "es", "manual").key == "es-auto"  # cae en la otra
