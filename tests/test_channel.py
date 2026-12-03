from __future__ import annotations

import json
from datetime import UTC, datetime

import pytest

from algrano import channel
from algrano.channel import (
    ChannelEntry,
    ChannelListing,
    list_channel_videos,
    process_channel,
    select_entries,
)
from algrano.config import LabelSettings
from algrano.models import (
    InvalidSummaryError,
    NoSubtitlesError,
    ProviderUnavailableError,
    VideoError,
    VideoResult,
)
from algrano.storage import Store, catalog_path, write_json

CID = "UCxxxxxxxxxxxxxxxxxxxxxx"
URL = "https://www.youtube.com/@canal"


def vid(n: int) -> str:
    return f"vid{n:08d}"


def entry(n: int, date: str | None = None, order: int | None = None) -> ChannelEntry:
    return ChannelEntry(
        vid(n),
        f"Título {n}",
        f"https://www.youtube.com/watch?v={vid(n)}",
        date,
        n if order is None else order,
    )


# --------------------------------------------------------------------------- selección


def test_select_all_without_limit():
    entries = [entry(1, "20200101"), entry(2), entry(3, "20210101")]
    assert select_entries(entries, None) == entries


def test_select_limit_most_recent_first_undated_last_stable():
    entries = [
        entry(0),
        entry(1, "20200101"),
        entry(2, "20220101"),
        entry(3),
        entry(4, "20220101"),
        entry(5, "20210101"),
    ]
    assert [e.order for e in select_entries(entries, 4)] == [2, 4, 5, 1]
    assert [e.order for e in select_entries(entries, 5)] == [2, 4, 5, 1, 0]
    assert [e.order for e in select_entries(entries, 99)] == [2, 4, 5, 1, 0, 3]


def test_select_limit_applies_to_entries_needing_processing():
    entries = [entry(1, "20200101"), entry(2, "20220101"), entry(3, "20210101"), entry(4)]
    done = {entries[1].video_id, entries[2].video_id}  # los dos más recientes ya resumidos
    picked = select_entries(entries, 2, lambda e: e.video_id not in done)
    assert [e.order for e in picked] == [1, 4]


# --------------------------------------------------------------------------- enumeración


def flat(entries, **info):
    return {"channel_id": CID, "channel": "Mi Canal", "entries": entries, **info}


def raw(n, **kw):
    return {"id": vid(n), "title": f"T{n}", "url": f"https://www.youtube.com/shorts/{vid(n)}", **kw}


def test_list_videos_tabs_dedupe_dates_and_live():
    ts = int(datetime(2024, 3, 5, tzinfo=UTC).timestamp())
    tabs = {
        "videos": flat([raw(1, timestamp=ts), raw(2, upload_date="20230102"), raw(3)]),
        "shorts": flat([raw(1), raw(4)]),
        "streams": flat(
            [
                raw(5, live_status="is_live"),
                raw(6, live_status="is_upcoming"),
                raw(7, live_status="post_live"),
                raw(8, live_status="was_live", release_timestamp=ts),
            ]
        ),
    }
    asked = []

    def extract(url):
        asked.append(url)
        return tabs[url.rsplit("/", 1)[1]]

    listing = list_channel_videos("https://www.youtube.com/@canal/videos", extract)
    assert asked == [f"{URL}/videos", f"{URL}/shorts", f"{URL}/streams"]
    assert (listing.channel_id, listing.channel_name, listing.channel_url) == (CID, "Mi Canal", URL)
    assert [(e.video_id, e.upload_date, e.order) for e in listing.entries] == [
        (vid(1), "20240305", 0),
        (vid(2), "20230102", 1),
        (vid(3), None, 2),
        (vid(4), None, 3),
        (vid(8), "20240305", 4),
    ]
    assert listing.entries[0].url == f"https://www.youtube.com/watch?v={vid(1)}"


def test_list_videos_missing_tab_not_fatal():
    def extract(url):
        if url.endswith(("/shorts", "/streams")):
            raise VideoError("This channel does not have a shorts tab")
        return flat([raw(1)], channel=None, uploader="Subido")

    listing = list_channel_videos(URL, extract)
    assert [e.video_id for e in listing.entries] == [vid(1)]
    assert listing.channel_name == "Subido"


def test_list_videos_channel_not_found():
    def extract(url):
        raise VideoError("channel does not exist")

    with pytest.raises(VideoError, match="channel does not exist"):
        list_channel_videos(URL, extract)


def test_list_videos_empty_tab_entries():
    listing = list_channel_videos(URL, lambda url: flat(None))
    assert listing.entries == []


# --------------------------------------------------------------------------- ejecución


class Env:
    """Entorno de ejecución con listado, proceso e índice falsos."""

    def __init__(self, tmp_path, monkeypatch, entries):
        self.store = Store(tmp_path / "out")
        self.entries = entries
        self.processed: list[str] = []
        self.behaviour: dict[str, object] = {}
        self.indexes: list[dict] = []
        self.logs: list[str] = []
        monkeypatch.setattr(channel, "write_index", self._write_index)

    def _write_index(self, channel_dir, name, catalog, profile=None):
        self.indexes.append(json.loads(json.dumps(catalog)))
        path = channel_dir / "_indice.md"
        path.write_text("idx", encoding="utf-8")
        return path

    def list_videos(self, url):
        return ChannelListing(CID, "Mi Canal", URL, list(self.entries))

    @property
    def channel_dir(self):
        return self.store.channel_dir(CID, "Mi Canal")

    def catalog(self):
        return json.loads(catalog_path(self.channel_dir).read_text(encoding="utf-8"))

    def process(self, url, **kw):
        video_id = url.split("=")[1]
        self.processed.append(video_id)
        action = self.behaviour.get(video_id)
        if isinstance(action, BaseException):
            raise action
        if callable(action):
            action()
        path = self.channel_dir / f"{video_id}.md"
        path.write_text("md", encoding="utf-8")
        return VideoResult(
            video_id, "summarized", summary_path=str(path), central_idea=f"idea {video_id}"
        )

    def run(self, **kw):
        return process_channel(
            URL,
            store=self.store,
            youtube=None,
            llm=None,
            log=self.logs.append,
            list_videos=self.list_videos,
            process=self.process,
            **kw,
        )


@pytest.fixture
def env(tmp_path, monkeypatch):
    return Env(tmp_path, monkeypatch, [entry(i, f"2024010{i}") for i in range(1, 5)])


def test_full_run_and_resume(env):
    result = env.run()
    assert result.summarized == 4
    assert result.stopped_by_provider is False
    assert result.index_path == env.channel_dir / "_indice.md"
    assert result.catalog_path == catalog_path(env.channel_dir)
    cat = env.catalog()
    assert (cat["channel_id"], cat["channel_name"], cat["channel_url"]) == (CID, "Mi Canal", URL)
    item = cat["videos"][vid(2)]
    assert item["status"] == "summarized"
    assert item["summary_file"] == f"{vid(2)}.md"
    assert item["central_idea"] == f"idea {vid(2)}"
    assert item["upload_date"] == "20240102"
    assert "[3/4] Título 3" in env.logs

    env.processed.clear()
    result = env.run()
    assert env.processed == []
    assert result.summarized == 4
    assert any("reutiliza" in m for m in env.logs)


def test_refresh_summary_reprocesses(env):
    env.run()
    env.processed.clear()
    env.run(refresh_summary=True)
    assert len(env.processed) == 4


def test_summarized_with_missing_file_is_reprocessed(env):
    env.run()
    (env.channel_dir / f"{vid(1)}.md").unlink()
    env.processed.clear()
    env.run()
    assert env.processed == [vid(1)]


def test_limit_selects_recent_pending(env):
    result = env.run(limit=2)
    assert env.processed == [vid(4), vid(3)]
    assert result.summarized == 2
    cat = env.catalog()
    assert cat["videos"][vid(1)]["status"] == "pending"
    assert len(cat["videos"]) == 4


def test_limit_skips_already_summarized(env):
    env.run(limit=2)  # resume los 2 más recientes
    env.processed.clear()
    env.run(limit=2)
    assert env.processed == [vid(2), vid(1)]
    assert any("2 pendientes (máximo 2)" in m for m in env.logs)
    env.processed.clear()
    env.run(limit=2)  # nada pendiente: no procesa nada
    assert env.processed == []


def test_catalog_merge_preserves_old_entries(env):
    env.run()
    env.entries = [entry(1, "20240101", order=0), entry(9, None, 1)]
    env.entries[0] = ChannelEntry(vid(1), "Renombrado", entry(1).url, "20240101", 7)
    env.processed.clear()
    env.run()
    cat = env.catalog()
    assert set(cat["videos"]) == {vid(i) for i in (1, 2, 3, 4, 9)}
    assert cat["videos"][vid(1)]["title"] == "Renombrado"
    assert cat["videos"][vid(1)]["order"] == 7
    assert cat["videos"][vid(1)]["status"] == "summarized"
    assert cat["videos"][vid(9)]["status"] == "summarized"  # procesado: venía de la enumeración
    assert env.processed == [vid(9)]


def test_known_date_not_erased_by_unknown(env):
    env.run()
    env.entries = [entry(1, None)]
    env.run()
    assert env.catalog()["videos"][vid(1)]["upload_date"] == "20240101"


def test_no_subtitles_and_failures_do_not_stop_and_are_retried(env):
    env.behaviour = {
        vid(1): NoSubtitlesError("sin pista"),
        vid(2): VideoError("privado"),
        vid(3): InvalidSummaryError("mal esquema"),
    }
    result = env.run()
    assert env.processed == [vid(i) for i in (1, 2, 3, 4)]
    assert (result.summarized, result.no_subtitles, result.failed, result.pending) == (1, 1, 2, 0)
    cat = env.catalog()["videos"]
    assert cat[vid(1)]["status"] == "no_subtitles" and cat[vid(1)]["reason"] == "sin pista"
    assert cat[vid(2)]["status"] == "failed" and cat[vid(2)]["reason"] == "privado"
    assert cat[vid(3)]["status"] == "failed"

    env.behaviour = {}
    env.processed.clear()
    result = env.run()
    assert env.processed == [vid(1), vid(2), vid(3)]
    assert result.summarized == 4
    assert env.catalog()["videos"][vid(1)]["reason"] is None


def test_provider_unavailable_stops_batch(env):
    env.behaviour = {vid(2): ProviderUnavailableError("límite de uso")}
    result = env.run()
    assert env.processed == [vid(1), vid(2)]
    assert result.stopped_by_provider is True
    assert (result.summarized, result.pending) == (1, 3)
    cat = env.catalog()["videos"]
    assert cat[vid(2)]["status"] == "pending"
    assert cat[vid(2)]["reason"] == "límite de uso"
    assert cat[vid(3)]["status"] == "pending"
    assert len(env.indexes) == 1
    assert env.indexes[0]["videos"][vid(1)]["status"] == "summarized"
    assert result.index_path.exists()

    env.behaviour = {}
    env.processed.clear()
    result = env.run()
    assert env.processed == [vid(2), vid(3), vid(4)]
    assert result.stopped_by_provider is False


def test_interrupted_after_summary_saved_is_reused(env):
    # El resumen se guardó (markdown existe) pero el catálogo quedó 'pending'.
    (env.channel_dir).mkdir(parents=True, exist_ok=True)
    (env.channel_dir / f"{vid(1)}.md").write_text("md", encoding="utf-8")
    result = env.run()
    assert vid(1) in env.processed
    assert env.catalog()["videos"][vid(1)]["status"] == "summarized"
    assert result.summarized == 4


def test_catalog_written_after_each_video(env):
    seen: dict[str, dict] = {}

    def inspect(n):
        def check():
            seen[vid(n)] = {k: v["status"] for k, v in env.catalog()["videos"].items()}

        return check

    env.behaviour = {vid(2): inspect(2), vid(3): inspect(3)}
    env.run()
    assert seen[vid(2)][vid(1)] == "summarized"
    assert seen[vid(2)][vid(2)] == "pending"
    assert seen[vid(3)][vid(2)] == "summarized"
    assert seen[vid(3)][vid(3)] == "pending"


def test_keyboard_interrupt_saves_catalog_and_reraises(env):
    env.behaviour = {vid(3): KeyboardInterrupt()}
    with pytest.raises(KeyboardInterrupt):
        env.run()
    cat = env.catalog()["videos"]
    assert cat[vid(1)]["status"] == "summarized"
    assert cat[vid(2)]["status"] == "summarized"
    assert cat[vid(3)]["status"] == "pending"
    assert len(env.indexes) == 1
    assert env.processed == [vid(1), vid(2), vid(3)]


def test_original_title_and_exact_date_survive_reenumeration(env):
    original = env.process

    def process(url, **kw):
        result = original(url, **kw)
        result.title = f"Título original {url.split('=')[1]}"
        result.upload_date = "20230101"
        return result

    env.process = process
    env.run()
    env.run()  # nueva enumeración con títulos "traducidos" y fechas aproximadas
    item = env.catalog()["videos"][vid(1)]
    assert item["title"] == f"Título original {vid(1)}"
    assert item["upload_date"] == "20230101"


def test_reused_summary_adopts_title_from_video_json(env):
    env.run()
    slug = vid(1)
    write_json(
        env.store.video_dir(env.channel_dir, slug) / "video.json",
        {"title": "Título real", "upload_date": "20200202"},
    )
    env.processed.clear()
    env.run()
    assert env.processed == []
    item = env.catalog()["videos"][vid(1)]
    assert (item["title"], item["upload_date"]) == ("Título real", "20200202")


# --------------------------------------------------------------------------- etiquetas


class LabelLLM:
    def __init__(self, exc=None):
        self.calls = 0
        self.exc = exc

    def __call__(self, prompt, schema):
        self.calls += 1
        if self.exc:
            raise self.exc
        return {
            "category": "Tecnología",
            "new_category": True,
            "reason": "r",
            "channel_fit": "sin_referencia",
            "tags": ["ia"],
        }


def seed_summary(env, n):
    slug = vid(n)
    write_json(
        env.store.video_dir(env.channel_dir, slug) / "es-manual" / "summary.json",
        {
            "central_idea": "Idea",
            "key_points": [{"text": "P", "segment_ids": [1]}],
            "overview": [],
            "examples": [],
        },
    )


def run_labels(env, llm, **kw):
    return process_channel(
        URL,
        store=env.store,
        youtube=None,
        llm=llm,
        log=env.logs.append,
        list_videos=env.list_videos,
        process=env.process,
        labels_settings=LabelSettings(),
        **kw,
    )


def test_process_passes_labels_and_catalog_stores_them(env):
    seen = {}

    def process(url, **kw):
        seen.update(kw)
        res = env.process(url, **kw)
        res.category, res.tags = "Ciencia", ["física"]
        return res

    env.entries = env.entries[:1]
    process_channel(
        URL,
        store=env.store,
        youtube=None,
        llm=None,
        list_videos=env.list_videos,
        process=process,
        labels_settings=LabelSettings(),
        refresh_labels=True,
    )
    assert seen["refresh_labels"] is True
    assert seen["labels_settings"] == LabelSettings()
    item = env.catalog()["videos"][vid(1)]
    assert (item["category"], item["tags"]) == ("Ciencia", ["física"])


def test_reuse_branch_backfills_labels(env):
    env.entries = env.entries[:2]
    env.run()
    for n in (1, 2):
        seed_summary(env, n)
    env.processed.clear()
    llm = LabelLLM()
    result = run_labels(env, llm)
    assert env.processed == []
    assert llm.calls == 2
    assert result.summarized == 2
    item = env.catalog()["videos"][vid(1)]
    assert (item["category"], item["tags"]) == ("Tecnología", ["ia"])
    assert (env.channel_dir / ".algrano" / vid(1) / "labels.json").exists()
    run_labels(env, llm)
    assert llm.calls == 2  # ya clasificados: se reutilizan


def test_reuse_branch_provider_unavailable_stops_batch(env):
    env.run()
    for n in range(1, 5):
        seed_summary(env, n)
    llm = LabelLLM(ProviderUnavailableError("límite"))
    result = run_labels(env, llm)
    assert result.stopped_by_provider is True
    assert llm.calls == 1


def test_labels_disabled_does_not_classify_reused(env):
    env.entries = env.entries[:1]
    env.run()
    seed_summary(env, 1)
    llm = LabelLLM()
    process_channel(
        URL,
        store=env.store,
        youtube=None,
        llm=llm,
        list_videos=env.list_videos,
        process=env.process,
    )
    assert llm.calls == 0


def test_video_ids_restrict_run_to_selected_videos(env):
    result = env.run(video_ids=[vid(2), vid(3)])
    assert sorted(env.processed) == [vid(2), vid(3)]
    assert result.summarized == 2
    # El resto del canal queda registrado en el catálogo, sin procesar.
    assert env.catalog()["videos"][vid(1)]["status"] == "pending"
