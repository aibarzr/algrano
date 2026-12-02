from __future__ import annotations

import json
from pathlib import Path

import pytest

from algrano.config import LabelSettings
from algrano.models import (
    InvalidSummaryError,
    NoSubtitlesError,
    ProviderError,
    ProviderUnavailableError,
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


# --------------------------------------------------------------------------- etiquetas


class LabelLLM(FakeLLM):
    """Responde al resumen o a la clasificación según el esquema."""

    def __init__(self, fail_labels=None, category="Tecnología"):
        super().__init__()
        self.label_calls = 0
        self.fail_labels = fail_labels
        self.category = category

    def __call__(self, prompt, schema):
        if "channel_fit" not in schema.get("properties", {}):
            return super().__call__(prompt, schema)
        self.label_calls += 1
        if self.fail_labels:
            raise self.fail_labels
        return {
            "category": self.category,
            "new_category": True,
            "reason": "Habla de IA.",
            "channel_fit": "sin_referencia",
            "tags": ["ia", "python"],
        }


LABELS = LabelSettings()


def labels_file(res):
    out = Path(res.summary_path).parent
    return out / ".algrano" / "video-guay-de-ia" / "labels.json"


def test_labels_written_and_in_markdown(tmp_path):
    res = run(tmp_path, FakeYouTube(), LabelLLM(), labels_settings=LABELS)
    assert (res.category, res.tags) == ("Tecnología", ["ia", "python"])
    data = json.loads(labels_file(res).read_text())
    assert data["category"] == "Tecnología"
    text = Path(res.summary_path).read_text()
    assert "Categoría: Tecnología" in text
    assert "#ia" in text
    tdir = Path(res.summary_path).parent / ".algrano" / "video-guay-de-ia" / "es-manual"
    assert "Categoría: Tecnología" in (tdir / "video-guay-de-ia.md").read_text()


def test_labels_disabled_by_default(tmp_path):
    llm = LabelLLM()
    res = run(tmp_path, FakeYouTube(), llm)
    assert llm.label_calls == 0
    assert res.category is None
    assert not labels_file(res).exists()


def test_disabled_keeps_existing_labels_in_markdown(tmp_path):
    yt, llm = FakeYouTube(), LabelLLM()
    run(tmp_path, yt, llm, labels_settings=LABELS)
    res = run(tmp_path, yt, llm, labels_settings=LabelSettings(enabled=False))
    assert llm.label_calls == 1
    assert res.category == "Tecnología"
    assert "Categoría: Tecnología" in Path(res.summary_path).read_text()


def test_refresh_summary_does_not_reclassify_but_refresh_labels_does(tmp_path):
    yt, llm = FakeYouTube(), LabelLLM()
    run(tmp_path, yt, llm, labels_settings=LABELS)
    run(tmp_path, yt, llm, labels_settings=LABELS, refresh_summary=True)
    assert llm.label_calls == 1
    llm.category = "Ciencia"
    res = run(tmp_path, yt, llm, labels_settings=LABELS, refresh_labels=True)
    assert llm.label_calls == 2
    assert res.category == "Ciencia"
    assert "Categoría: Ciencia" in Path(res.summary_path).read_text()


def test_classification_failure_does_not_fail_video(tmp_path):
    logs = []
    llm = LabelLLM(fail_labels=InvalidSummaryError("mal"))
    res = run(tmp_path, FakeYouTube(), llm, labels_settings=LABELS, log=logs.append)
    assert res.status == "summarized"
    assert res.category is None
    assert not labels_file(res).exists()
    assert Path(res.summary_path).exists()


def test_provider_unavailable_in_labels_propagates(tmp_path):
    llm = LabelLLM(fail_labels=ProviderUnavailableError("límite"))
    with pytest.raises(ProviderUnavailableError):
        run(tmp_path, FakeYouTube(), llm, labels_settings=LABELS)
