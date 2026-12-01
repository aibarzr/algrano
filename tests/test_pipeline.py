from __future__ import annotations

import json
from pathlib import Path

import pytest

from algrano.models import (
    NoSubtitlesError,
    ProviderError,
    Track,
    VideoMeta,
)
from algrano.pipeline import process_video
from algrano.storage import Store

FIX = Path(__file__).parent / "fixtures"
URL = "https://www.youtube.com/watch?v=jNQXAC9IVRw"


class FakeYouTube:
    def __init__(self, tracks=None):
        self.tracks = tracks or [
            Track("es", "manual", "http://x/es-manual"),
            Track("en", "auto", "http://x/en-auto"),
        ]
        self.downloads: list[str] = []

    def video_meta(self, url):
        return VideoMeta(
            video_id="jNQXAC9IVRw",
            title="Vídeo guay de IA",
            url=url,
            channel_id="UCxxxxxxxxxxxxxxxxxxxxxx",
            channel_name="Mi Canal",
            tracks=self.tracks,
        )

    def download_track(self, track):
        self.downloads.append(track.key)
        name = "json3_auto.json" if track.origin == "auto" else "json3_manual.json"
        return (FIX / name).read_bytes()


class FakeLLM:
    def __init__(self, fail=None):
        self.calls = 0
        self.fail = fail

    def __call__(self, prompt, schema):
        self.calls += 1
        if self.fail:
            raise self.fail
        return {
            "central_idea": f"Idea {self.calls}",
            "key_points": [{"text": "Punto", "segment_ids": [1]}],
            "overview": [{"text": "Párrafo", "segment_ids": [1]}],
            "examples": [],
        }


def run(tmp_path, yt, llm, **kw):
    return process_video(URL, store=Store(tmp_path / "output"), youtube=yt, llm=llm, **kw)


def test_first_run_layout(tmp_path):
    yt, llm, logs = FakeYouTube(), FakeLLM(), []
    res = run(tmp_path, yt, llm, log=logs.append)
    out = tmp_path / "output" / "mi-canal"
    assert res.status == "summarized"
    assert res.central_idea == "Idea 1"
    assert Path(res.summary_path) == out / "video-guay-de-ia.md"
    assert (out / "video-guay-de-ia.md").read_text().startswith("#")
    base = out / ".algrano"
    assert (base / "canal.json").exists()
    vdir = base / "video-guay-de-ia"
    assert json.loads((vdir / "video.json").read_text())["slug"] == "video-guay-de-ia"
    for name in ("subtitles.json3", "transcript.json", "summary.json", "video-guay-de-ia.md"):
        assert (vdir / "es-manual" / name).exists()
    assert "Pista: es-manual" in logs
    assert yt.downloads == ["es-manual"]


def test_second_run_reuses(tmp_path):
    yt, llm = FakeYouTube(), FakeLLM()
    run(tmp_path, yt, llm)
    logs = []
    res = run(tmp_path, yt, llm, log=logs.append)
    assert yt.downloads == ["es-manual"]
    assert llm.calls == 1
    assert res.central_idea == "Idea 1"
    assert "Reutilizando transcripción" in logs
    assert "Reutilizando resumen" in logs


def test_refresh_summary(tmp_path):
    yt, llm = FakeYouTube(), FakeLLM()
    run(tmp_path, yt, llm)
    res = run(tmp_path, yt, llm, refresh_summary=True)
    assert llm.calls == 2
    assert yt.downloads == ["es-manual"]
    assert res.central_idea == "Idea 2"
    assert "Idea 2" in Path(res.summary_path).read_text()


def test_only_transcript_exists(tmp_path):
    yt, llm = FakeYouTube(), FakeLLM()
    res = run(tmp_path, yt, llm)
    tdir = Path(res.summary_path).parent / ".algrano" / "video-guay-de-ia" / "es-manual"
    (tdir / "summary.json").unlink()
    run(tmp_path, yt, llm)
    assert llm.calls == 2
    assert yt.downloads == ["es-manual"]
    assert (tdir / "summary.json").exists()


def test_reuses_subtitles_without_transcript(tmp_path):
    yt, llm = FakeYouTube(), FakeLLM()
    res = run(tmp_path, yt, llm)
    tdir = Path(res.summary_path).parent / ".algrano" / "video-guay-de-ia" / "es-manual"
    (tdir / "transcript.json").unlink()
    run(tmp_path, yt, llm)
    assert yt.downloads == ["es-manual"]
    assert (tdir / "transcript.json").exists()


def test_provider_failure_keeps_previous(tmp_path):
    yt = FakeYouTube()
    res = run(tmp_path, yt, FakeLLM())
    visible = Path(res.summary_path)
    tdir = visible.parent / ".algrano" / "video-guay-de-ia" / "es-manual"
    before = (
        visible.read_text(),
        (tdir / "summary.json").read_text(),
        (tdir / "video-guay-de-ia.md").read_text(),
    )
    with pytest.raises(ProviderError):
        run(tmp_path, yt, FakeLLM(fail=ProviderError("boom")), refresh_summary=True)
    after = (
        visible.read_text(),
        (tdir / "summary.json").read_text(),
        (tdir / "video-guay-de-ia.md").read_text(),
    )
    assert before == after


def test_no_matching_track(tmp_path):
    yt = FakeYouTube(tracks=[Track("fr", "manual", "http://x/fr")])
    with pytest.raises(NoSubtitlesError) as exc:
        run(tmp_path, yt, FakeLLM())
    assert exc.value.available_langs == ["fr"]
    assert yt.downloads == []


def test_empty_transcript(tmp_path):
    class Empty(FakeYouTube):
        def download_track(self, track):
            return b'{"events": []}'

    with pytest.raises(NoSubtitlesError):
        run(tmp_path, Empty(), FakeLLM())


def test_auto_track_warning(tmp_path):
    yt = FakeYouTube(tracks=[Track("es", "auto", "http://x/es-auto")])
    res = run(tmp_path, yt, FakeLLM())
    assert "automáticos" in Path(res.summary_path).read_text()


def test_lang_override_separate_track(tmp_path):
    yt, llm = FakeYouTube(), FakeLLM()
    res = run(tmp_path, yt, llm)
    visible = Path(res.summary_path)
    manual = visible.read_text()
    run(tmp_path, yt, llm, lang="en")
    vdir = visible.parent / ".algrano" / "video-guay-de-ia"
    assert (vdir / "en-auto" / "transcript.json").exists()
    assert (vdir / "es-manual" / "video-guay-de-ia.md").read_text() == manual
    assert visible.read_text() != manual
    assert "automáticos" in visible.read_text()
    assert yt.downloads == ["es-manual", "en-auto"]


def test_old_summary_without_overview_is_reused_with_hint(tmp_path):
    yt, llm = FakeYouTube(), FakeLLM()
    res = run(tmp_path, yt, llm)
    summary_json = next((tmp_path / "output").rglob("summary.json"))
    data = json.loads(summary_json.read_text())
    data.pop("overview")
    summary_json.write_text(json.dumps(data))
    logs = []
    res = run(tmp_path, yt, llm, log=logs.append)
    assert llm.calls == 1
    assert "## Resumen" not in Path(res.summary_path).read_text()
    assert any("--refresh-summary" in m for m in logs)
