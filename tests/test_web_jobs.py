from __future__ import annotations

import os
import threading
import time
from datetime import UTC

import pytest
from fastapi.testclient import TestClient

from algrano.channel import ChannelRunResult
from algrano.models import ProviderUnavailableError, VideoResult
from algrano.web.app import create_app
from algrano.web.jobs import JobManager

VIDEO = "https://www.youtube.com/watch?v=jNQXAC9IVRw"
CHANNEL = "https://www.youtube.com/@canal"


@pytest.fixture(autouse=True)
def isolated_env(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    for var in list(os.environ):
        if var.startswith("ALGRANO_"):
            monkeypatch.delenv(var)


def client_for(app):
    return TestClient(app, base_url="http://localhost:8765")


def make_app(tmp_path, **fakes):
    app = create_app(tmp_path / "output")
    app.state.jobs = JobManager(
        tmp_path / "output",
        None,
        make_llm=lambda settings: "llm",
        youtube_factory=lambda: "yt",
        **fakes,
    )
    return app


def wait(manager, job_id, states=("done", "failed", "cancelled", "stopped_by_provider")):
    deadline = time.monotonic() + 5
    while time.monotonic() < deadline:
        job = manager.get(job_id)
        if job.status in states:
            return job
        time.sleep(0.01)
    raise AssertionError(f"timeout: {manager.get(job_id).status}")


def test_video_success(tmp_path):
    summary = tmp_path / "output" / "canal" / "mi-video.md"

    def fake_video(url, **kw):
        kw["log"]("Pista: es")
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path=str(summary))

    app = make_app(tmp_path, process_video=fake_video)
    client = client_for(app)
    response = client.post(
        "/trabajos",
        content=f"url={VIDEO}&lang=en&harness=claude&limit=&refresh_summary=1",
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    job_id = response.headers["location"].rsplit("/", 1)[1]
    job = wait(app.state.jobs, job_id)
    assert job.status == "done"
    assert job.harness == "claude"
    assert job.params["refresh_summary"] is True
    assert job.lines[0].startswith("Harness: Claude Code")
    assert "Pista: es" in job.lines
    page = client.get(f"/trabajos/{job_id}")
    assert 'href="/c/canal/mi-video"' in page.text
    assert job_id in client.get("/trabajos").text


def test_channel_counts_and_provider_stop(tmp_path):
    def fake_channel(url, **kw):
        assert kw["limit"] == 2
        return ChannelRunResult(
            summarized=3,
            failed=1,
            pending=4,
            stopped_by_provider=True,
            index_path=tmp_path / "output" / "canal" / "_indice.md",
        )

    app = make_app(tmp_path, process_channel=fake_channel)
    job = app.state.jobs.submit({"url": CHANNEL, "limit": "2"})
    job = wait(app.state.jobs, job.id)
    assert job.status == "stopped_by_provider"
    assert job.result["counts"] == {
        "summarized": 3,
        "no_subtitles": 0,
        "failed": 1,
        "pending": 4,
    }
    page = client_for(app).get(f"/trabajos/{job.id}").text
    assert 'href="/c/canal"' in page
    assert "no está disponible" in page


def test_provider_error_video(tmp_path):
    def fake_video(url, **kw):
        raise ProviderUnavailableError("sin sesión")

    app = make_app(tmp_path, process_video=fake_video)
    job = wait(app.state.jobs, app.state.jobs.submit({"url": VIDEO}).id)
    assert job.status == "stopped_by_provider"


def test_unexpected_error_fails(tmp_path):
    def fake_video(url, **kw):
        raise RuntimeError("boom")

    app = make_app(tmp_path, process_video=fake_video)
    job = wait(app.state.jobs, app.state.jobs.submit({"url": VIDEO}).id)
    assert job.status == "failed"
    assert "boom" in job.result["error"]


def test_cancel_queued_and_running(tmp_path):
    started = threading.Event()

    def fake_channel(url, **kw):
        started.set()
        while True:
            kw["log"]("tick")
            time.sleep(0.01)

    app = make_app(tmp_path, process_channel=fake_channel)
    manager = app.state.jobs
    first = manager.submit({"url": CHANNEL})
    second = manager.submit({"url": CHANNEL})
    assert started.wait(5)
    assert manager.cancel(second.id).status == "cancelled"
    client = client_for(app)
    response = client.post(f"/trabajos/{first.id}/cancelar", follow_redirects=False)
    assert response.status_code == 303
    assert wait(manager, first.id).status == "cancelled"
    assert manager.get(second.id).status == "cancelled"


def test_invalid_url_400(tmp_path):
    client = client_for(make_app(tmp_path))
    response = client.post("/trabajos", data={"url": "https://example.com/x"})
    assert response.status_code == 400
    assert "callout-error" in response.text
    assert client.app.state.jobs.list() == []


def test_invalid_harness_400(tmp_path):
    client = client_for(make_app(tmp_path))
    response = client.post("/trabajos", data={"url": VIDEO, "harness": "nope"})
    assert response.status_code == 400


def test_detect(tmp_path):
    client = client_for(make_app(tmp_path))
    assert "Vídeo" in client.get("/nuevo/detectar", params={"url": VIDEO}).text
    assert "Canal" in client.get("/nuevo/detectar", params={"url": CHANNEL}).text
    assert "URL no válida" in client.get("/nuevo/detectar", params={"url": "hola"}).text
    assert client.get("/nuevo").status_code == 200


def test_harness_selector_efforts(tmp_path):
    from algrano.harnesses import HARNESSES

    client = client_for(make_app(tmp_path))
    for name, harness in HARNESSES.items():
        text = client.get("/harness-selector", params={"harness": name}).text
        assert text.lstrip().startswith("<div")
        for effort in harness.efforts:
            assert f'value="{effort}"' in text
        assert f"por defecto de {harness.label}" in text
    # esfuerzo no válido para el harness se descarta
    only_other = (
        next(e for e in HARNESSES["claude"].efforts if e not in HARNESSES["antigravity"].efforts)
        if set(HARNESSES["claude"].efforts) - set(HARNESSES["antigravity"].efforts)
        else None
    )
    if only_other:
        text = client.get(
            "/harness-selector", params={"harness": "antigravity", "reasoning_effort": only_other}
        ).text
        assert f'value="{only_other}"' not in text


def test_sse_stream(tmp_path):
    def fake_video(url, **kw):
        kw["log"]("uno <b>")
        kw["log"]("dos")
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path="x.md")

    app = make_app(tmp_path, process_video=fake_video)
    job = app.state.jobs.submit({"url": VIDEO})
    client = client_for(app)
    with client.stream("GET", f"/trabajos/{job.id}/stream") as response:
        body = "".join(response.iter_text())
    assert "event: log" in body
    assert '<span class="log-line">uno &lt;b&gt;</span>' in body
    assert '<span class="log-line">dos</span>' in body
    assert "event: done" in body
    assert body.index("event: done") > body.index("dos")
    assert "Completado" in body


def test_update_progress_parsing():
    from algrano.web.jobs import update_progress

    p = {"done": 0, "total": 0, "failed": 0}
    assert not update_progress(p, "Enumerando vídeos del canal…")
    assert not update_progress(p, "Bloque 2/5…")
    assert update_progress(p, "[1/3] Primero")
    assert p == {"done": 0, "total": 3, "failed": 0}
    assert update_progress(p, "[2/3] Segundo (resumen existente, se reutiliza)")
    assert update_progress(p, "Error: boom")
    assert update_progress(p, "[3/3] Tercero")
    assert p == {"done": 2, "total": 3, "failed": 1}
    assert not update_progress(p, "[9/3] absurdo")
    assert not update_progress(p, "[0/3] absurdo")


def test_channel_progress_tracked_and_streamed(tmp_path):
    def fake_channel(url, **kw):
        log = kw["log"]
        log("[1/4] A")
        log("[2/4] B")
        log("Error: fallo")
        log("[3/4] C")
        return ChannelRunResult(summarized=2, failed=1, pending=1, stopped_by_provider=True)

    app = make_app(tmp_path, process_channel=fake_channel)
    job = app.state.jobs.submit({"url": CHANNEL})
    job = wait(app.state.jobs, job.id)
    assert job.progress == {"done": 3, "total": 4, "failed": 1}
    client = client_for(app)
    page = client.get(f"/trabajos/{job.id}").text
    assert "3/4" in page and "1 fallido" in page and 'class="progress"' in page

    gate = threading.Event()

    def slow_channel(url, **kw):
        kw["log"]("[2/5] X")
        gate.wait(5)
        return ChannelRunResult(summarized=5)

    app = make_app(tmp_path, process_channel=slow_channel)
    job = app.state.jobs.submit({"url": CHANNEL})
    client = client_for(app)
    threading.Timer(0.5, gate.set).start()
    with client.stream("GET", f"/trabajos/{job.id}/stream") as response:
        body = "".join(response.iter_text())
    assert "event: progress" in body
    assert "1/5" in body
    assert body.index("event: progress") < body.index("event: done")
    assert "5/5" in body.split("event: done")[1]


def test_relative_time():
    from datetime import datetime, timedelta

    from algrano.web.timefmt import relative_time

    now = datetime(2026, 5, 10, 12, 0, tzinfo=UTC)
    assert relative_time(now - timedelta(seconds=10), now) == "ahora"
    assert relative_time(now - timedelta(minutes=3), now) == "hace 3 min"
    assert relative_time(now - timedelta(hours=2, minutes=5), now) == "hace 2 h"
    assert relative_time(now - timedelta(days=2), now) == "08/05 12:00"
    assert relative_time(None) == "—"


def test_jobs_list_shows_titles_and_relative_time(tmp_path):
    _seed_library(tmp_path)

    def fake_video(url, **kw):
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path="x.md")

    app = make_app(
        tmp_path, process_video=fake_video, process_channel=lambda url, **kw: ChannelRunResult()
    )
    v = app.state.jobs.submit({"url": VIDEO})
    c = app.state.jobs.submit({"url": CHANNEL})
    wait(app.state.jobs, v.id)
    wait(app.state.jobs, c.id)
    page = client_for(app).get("/trabajos").text
    assert ">Me at the zoo</a>" in page
    assert ">Mi Canal</a>" in page
    assert VIDEO not in page
    assert "ahora</time>" in page
    unknown = app.state.jobs.submit({"url": "https://www.youtube.com/@otro"})
    wait(app.state.jobs, unknown.id)
    assert "Canal de YouTube (@otro)" in client_for(app).get("/trabajos/tabla").text


def test_htmx_submit_error_returns_fragment(tmp_path):
    client = client_for(make_app(tmp_path))
    r = client.post(
        "/trabajos",
        content="url=hola",
        headers={"HX-Request": "true", "Content-Type": "application/x-www-form-urlencoded"},
    )
    assert r.status_code == 400
    assert 'role="alert"' in r.text
    assert "<html" not in r.text and "command-form" not in r.text


def test_htmx_submit_success_redirects(tmp_path):
    app = make_app(tmp_path, process_video=lambda url, **kw: VideoResult("x" * 11, "summarized"))
    client = client_for(app)
    r = client.post(
        "/trabajos",
        content=f"url={VIDEO}",
        headers={"HX-Request": "true", "Content-Type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    assert r.status_code == 200
    assert r.headers["HX-Redirect"].startswith("/trabajos/")
    assert "Location" not in r.headers


def test_plain_submit_error_still_renders_page(tmp_path):
    client = client_for(make_app(tmp_path))
    r = client.post(
        "/trabajos",
        content="url=hola",
        headers={"Content-Type": "application/x-www-form-urlencoded"},
    )
    assert r.status_code == 400
    assert "<html" in r.text
    assert 'id="command-error"' in r.text and 'role="alert"' in r.text


def test_command_bar_wired_for_htmx(tmp_path):
    for path in ("/", "/nuevo"):
        text = client_for(make_app(tmp_path)).get(path).text
        assert 'hx-post="/trabajos"' in text
        assert 'id="command-error"' in text


def test_job_not_found(tmp_path):
    client = client_for(make_app(tmp_path))
    assert client.get("/trabajos/nada").status_code == 404
    assert client.get("/trabajos/nada/stream").status_code == 404


def test_active_jobs_fragment(tmp_path):
    release = threading.Event()

    def fake_video(url, **kw):
        release.wait(5)
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path="x.md")

    app = make_app(tmp_path, process_video=fake_video)
    client = client_for(app)
    assert client.get("/trabajos/activos").text == ""
    job = app.state.jobs.submit({"url": VIDEO})
    text = client.get("/trabajos/activos").text
    assert "activity-dot" in text and "sr-only" in text and ">1</span>" in text
    assert "1 en curso" in text
    release.set()
    wait(app.state.jobs, job.id)
    assert client.get("/trabajos/activos").text == ""


def test_jobs_pass_label_settings(tmp_path):
    seen: dict = {}

    def fake_video(url, **kw):
        seen.update(kw)
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path=str(tmp_path / "x.md"))

    app = make_app(tmp_path, process_video=fake_video)
    client = client_for(app)
    response = client.post(
        "/trabajos",
        content=f"url={VIDEO}&lang=&harness=codex&limit=",
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    job_id = response.headers["location"].rsplit("/", 1)[1]
    assert wait(app.state.jobs, job_id).status == "done"
    assert seen["labels_settings"] is not None
    assert seen["labels_settings"].enabled is True


def _relabel_result(stopped=False):
    from algrano.relabel import RelabelResult

    res = RelabelResult()
    res.counts["clasificados"] = 3
    res.stopped_by_provider = stopped
    if stopped:
        res.error = "límite"
    return res


@pytest.mark.parametrize(
    ("body", "scope", "back"),
    [
        ("only_pending=1", "library", "/"),
        ("canal=mi-canal", "channel", "/c/mi-canal"),
        ("canal=mi-canal&video=mi-video&force=1", "video", "/c/mi-canal/mi-video"),
    ],
)
def test_relabel_job_scopes(tmp_path, body, scope, back):
    seen: dict = {}

    def fake_relabel(store, settings_labels, llm, **kw):
        seen.update(kw)
        kw["log"]("Canal: x")
        return _relabel_result()

    app = make_app(tmp_path, relabel_fn=fake_relabel)
    client = client_for(app)
    response = client.post(
        "/trabajos/reclasificar",
        content=body,
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    assert response.status_code == 303
    job_id = response.headers["location"].rsplit("/", 1)[1]
    job = wait(app.state.jobs, job_id)
    assert job.status == "done"
    assert job.kind == "relabel"
    assert job.params["scope"] == scope
    assert job.result["relabel_counts"]["clasificados"] == 3
    assert job.result["back_href"] == back
    assert seen["only_pending"] is ("only_pending" in body)
    assert seen["force"] is ("force" in body)
    page = client.get(f"/trabajos/{job_id}")
    assert "Reclasificar" in page.text and "clasificados" in page.text
    assert "Reclasificar" in client.get("/trabajos").text


def test_relabel_job_provider_stop(tmp_path):
    app = make_app(tmp_path, relabel_fn=lambda *a, **kw: _relabel_result(stopped=True))
    client = client_for(app)
    response = client.post(
        "/trabajos/reclasificar",
        content="",
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    job_id = response.headers["location"].rsplit("/", 1)[1]
    job = wait(app.state.jobs, job_id)
    assert job.status == "stopped_by_provider"
    assert job.result["error"] == "límite"


def test_relabel_job_video_without_channel_400(tmp_path):
    client = client_for(make_app(tmp_path))
    response = client.post(
        "/trabajos/reclasificar",
        content="video=x",
        headers={"content-type": "application/x-www-form-urlencoded"},
    )
    assert response.status_code == 400


def test_relabel_job_cross_origin_rejected(tmp_path):
    client = client_for(make_app(tmp_path))
    response = client.post(
        "/trabajos/reclasificar",
        content="",
        headers={
            "content-type": "application/x-www-form-urlencoded",
            "origin": "https://evil.example",
        },
    )
    assert response.status_code == 403


def test_refresh_labels_checkbox_passed(tmp_path):
    seen: dict = {}

    def fake_video(url, **kw):
        seen.update(kw)
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path=str(tmp_path / "x.md"))

    app = make_app(tmp_path, process_video=fake_video)
    client = client_for(app)
    response = client.post(
        "/trabajos",
        content=f"url={VIDEO}&refresh_labels=1",
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    job_id = response.headers["location"].rsplit("/", 1)[1]
    assert wait(app.state.jobs, job_id).status == "done"
    assert seen["refresh_labels"] is True
    assert 'name="refresh_labels"' in client.get("/nuevo").text


def _seed_library(tmp_path):
    from algrano.storage import Store, catalog_path, write_json

    store = Store(tmp_path / "output")
    cdir = store.channel_dir("UC" + "a" * 22, "Mi Canal")
    slug = store.video_slug(cdir, "jNQXAC9IVRw", "Me at the zoo")
    store.visible_summary_path(cdir, slug).write_text("# x", encoding="utf-8")
    write_json(store.video_dir(cdir, slug) / "video.json", {"title": "Me at the zoo"})
    write_json(
        catalog_path(cdir),
        {
            "channel_url": CHANNEL,
            "videos": {
                "aaaaaaaaaaa": {"title": "p1", "status": "pending"},
                "bbbbbbbbbbb": {"title": "p2", "status": "pending"},
            },
        },
    )
    return cdir.name, slug


def test_detect_known_video_and_channel(tmp_path):
    cslug, vslug = _seed_library(tmp_path)
    client = client_for(make_app(tmp_path))
    text = client.get("/nuevo/detectar", params={"url": VIDEO}).text
    assert "Ya resumido" in text
    assert f'href="/c/{cslug}/{vslug}"' in text
    assert "Regenerar el resumen" in text
    text = client.get("/nuevo/detectar", params={"url": CHANNEL}).text
    assert "En biblioteca · 2 pendientes" in text
    assert f'href="/c/{cslug}"' in text


def test_detect_unknown_not_marked(tmp_path):
    _seed_library(tmp_path)
    client = client_for(make_app(tmp_path))
    other = "https://www.youtube.com/watch?v=aaaaaaaaaaa"
    assert "Ya resumido" not in client.get("/nuevo/detectar", params={"url": other}).text
    text = client.get("/nuevo/detectar", params={"url": "https://www.youtube.com/@otro"}).text
    assert "En biblioteca" not in text


def test_sse_status_event_on_start(tmp_path):
    gate = threading.Event()

    def fake_video(url, **kw):
        gate.wait(5)
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path="x.md")

    app = make_app(tmp_path, process_video=fake_video)
    job = app.state.jobs.submit({"url": VIDEO})
    client = client_for(app)
    threading.Timer(0.5, gate.set).start()
    with client.stream("GET", f"/trabajos/{job.id}/stream") as response:
        body = "".join(response.iter_text())
    assert "event: status" in body
    assert body.index("event: status") < body.index("event: done")


def test_job_state_shows_cancel_requested(tmp_path):
    started = threading.Event()
    release = threading.Event()

    def fake_video(url, **kw):
        started.set()
        release.wait(5)
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path="x.md")

    app = make_app(tmp_path, process_video=fake_video)
    manager = app.state.jobs
    job = manager.submit({"url": VIDEO})
    assert started.wait(5)
    client = client_for(app)
    page = client.get(f"/trabajos/{job.id}").text
    assert "/cancelar" in page and "Cancelación solicitada" not in page
    manager.cancel(job.id)
    assert job.cancel_requested
    page = client.get(f"/trabajos/{job.id}").text
    assert "Cancelación solicitada" in page and "Se detendrá al terminar la etapa actual" in page
    assert "/cancelar" not in page and "Cancelando" in page
    release.set()


def test_sse_status_event_reflects_cancel_requested(tmp_path):
    started = threading.Event()
    gate = threading.Event()

    def fake_video(url, **kw):
        started.set()
        gate.wait(5)
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path="x.md")

    app = make_app(tmp_path, process_video=fake_video)
    manager = app.state.jobs
    job = manager.submit({"url": VIDEO})
    assert started.wait(5)
    client = client_for(app)
    threading.Timer(0.5, lambda: manager.cancel(job.id)).start()
    threading.Timer(1.2, gate.set).start()
    with client.stream("GET", f"/trabajos/{job.id}/stream") as response:
        body = "".join(response.iter_text())
    assert body.count("event: status") >= 2
    assert "Cancelación solicitada" in body.split("event: done")[0]


def test_subtitle_kind_reaches_process_video(tmp_path):
    seen = {}

    def fake_video(url, **kw):
        seen.update(kw)
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path=str(tmp_path / "x.md"))

    app = make_app(tmp_path, process_video=fake_video)
    client = client_for(app)
    response = client.post(
        "/trabajos",
        content=f"url={VIDEO}&lang=es&subtitle_kind=auto&harness=claude&refresh_summary=1",
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    job = wait(app.state.jobs, response.headers["location"].rsplit("/", 1)[1])
    assert job.status == "done"
    assert seen["lang"] == "es" and seen["subtitle_kind"] == "auto"

def test_video_ids_restrict_channel_run(tmp_path):
    seen = {}

    def fake_channel(url, **kw):
        seen.update(kw)
        return ChannelRunResult(summarized=1)

    app = make_app(tmp_path, process_channel=fake_channel)
    client = client_for(app)
    r = client.post(
        "/trabajos",
        content=f"url={CHANNEL}&video_ids=aaaaaaaaaaa,bbbbbbbbbbb",
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    wait(app.state.jobs, r.headers["location"].rsplit("/", 1)[1])
    assert seen["video_ids"] == ["aaaaaaaaaaa", "bbbbbbbbbbb"]


def test_limit_error_is_retargeted_to_limit_field(tmp_path):
    client = client_for(make_app(tmp_path))
    r = client.post(
        "/trabajos",
        data={"url": CHANNEL, "limit": "0"},
        headers={"HX-Request": "true"},
    )
    assert r.status_code == 400
    assert r.headers["HX-Retarget"] == "#limit-error"
    assert "límite" in r.text

def test_list_splits_active_history_and_counter(tmp_path):
    release = threading.Event()

    def fake_video(url, **kw):
        release.wait(5)
        return VideoResult("jNQXAC9IVRw", "summarized", summary_path="x.md")

    app = make_app(tmp_path, process_video=fake_video)
    client = client_for(app)
    first = app.state.jobs.submit({"url": VIDEO})
    app.state.jobs.submit({"url": "https://www.youtube.com/watch?v=aaaaaaaaaaa"})
    deadline = time.monotonic() + 5
    while first.status != "running" and time.monotonic() < deadline:
        time.sleep(0.01)
    text = client.get("/trabajos/activos").text
    assert "1 en curso · 1 en cola" in text
    page = client.get("/trabajos").text
    assert "Activos" in page and "Historial" not in page
    assert "Vídeo de YouTube (jNQXAC9IVRw)" in page
    release.set()
    wait(app.state.jobs, first.id)
    page = client.get("/trabajos/tabla").text
    assert "Historial" in page and "se pierde al reiniciar el servidor" in page


def test_channel_current_video_and_outcome(tmp_path):
    release = threading.Event()

    def fake_channel(url, **kw):
        kw["log"]("[2/3] Mi vídeo actual")
        release.wait(5)
        return ChannelRunResult(summarized=1, no_subtitles=1, failed=1)

    app = make_app(tmp_path, process_channel=fake_channel)
    client = client_for(app)
    job = app.state.jobs.submit({"url": CHANNEL})
    deadline = time.monotonic() + 5
    while not job.current_video and time.monotonic() < deadline:
        time.sleep(0.01)
    assert "Ahora: Mi vídeo actual" in client.get(f"/trabajos/{job.id}").text
    release.set()
    wait(app.state.jobs, job.id)
    page = client.get(f"/trabajos/{job.id}").text
    assert "<b>3</b> revisados" in page
    assert "<b>1</b> con síntesis" in page and "<b>1</b> sin subtítulos" in page
    assert "<b>1</b> fallido" in page
    assert "<summary>Parámetros</summary>" in page and "<summary>Registro</summary>" in page
    assert page.index("revisados") < page.index("<summary>Parámetros</summary>")


def test_failed_missing_language_offers_retry_per_language(tmp_path):
    msg = "No hay subtítulos compatibles (es) para este vídeo. Idiomas disponibles: en, fr."

    def fake_video(url, **kw):
        return VideoResult("jNQXAC9IVRw", "no_subtitles", reason=msg)

    app = make_app(tmp_path, process_video=fake_video)
    client = client_for(app)
    job = app.state.jobs.submit({"url": VIDEO, "lang": "es"})
    wait(app.state.jobs, job.id)
    page = client.get(f"/trabajos/{job.id}").text
    assert "Reintentar en inglés" in page and "Reintentar en francés" in page
    assert 'action="/trabajos"' in page and 'name="lang" value="fr"' in page
    assert 'name="lang" value="es"' not in page
    assert f'name="url" value="{VIDEO}"' in page


def test_generic_failure_retry_and_cancel_resume(tmp_path):
    def boom(url, **kw):
        raise RuntimeError("x")

    app = make_app(tmp_path, process_video=boom)
    client = client_for(app)
    job = app.state.jobs.submit({"url": VIDEO, "refresh_summary": True})
    wait(app.state.jobs, job.id)
    page = client.get(f"/trabajos/{job.id}").text
    assert ">Reintentar</button>" in page and 'name="refresh_summary" value="1"' in page
    resp = client.post(
        "/trabajos",
        content=f"url={VIDEO}&refresh_summary=1",
        headers={"content-type": "application/x-www-form-urlencoded"},
        follow_redirects=False,
    )
    assert resp.status_code == 303
    app.state.jobs.get(job.id).status = "cancelled"
    page = client.get(f"/trabajos/{job.id}").text
    assert "Los resúmenes completados se conservan" in page and ">Reanudar</button>" in page


def test_provider_stop_actions(tmp_path):
    def stopped(url, **kw):
        return ChannelRunResult(summarized=1, pending=2, stopped_by_provider=True)

    app = make_app(tmp_path, process_channel=stopped)
    client = client_for(app)
    job = app.state.jobs.submit({"url": CHANNEL})
    wait(app.state.jobs, job.id)
    page = client.get(f"/trabajos/{job.id}").text
    assert "Reanudar pendientes" in page and "Cambiar de motor" in page
    assert "/nuevo?url=" in page


def test_retry_keeps_channel_video_scope(tmp_path):
    def stopped(url, **kw):
        return ChannelRunResult(summarized=1, pending=2, stopped_by_provider=True)

    app = make_app(tmp_path, process_channel=stopped)
    client = client_for(app)
    job = app.state.jobs.submit({"url": CHANNEL, "video_ids": ["aaaaaaaaaaa", "bbbbbbbbbbb"]})
    wait(app.state.jobs, job.id)
    page = client.get(f"/trabajos/{job.id}").text
    assert 'name="video_ids" value="aaaaaaaaaaa,bbbbbbbbbbb"' in page
    assert "/nuevo?" in page and "video_ids=aaaaaaaaaaa%2Cbbbbbbbbbb" in page


def test_job_not_found_links(tmp_path):
    page = client_for(make_app(tmp_path)).get("/trabajos/nada").text
    assert 'href="/"' in page and "Ir a la biblioteca" in page
    assert "síntesis guardadas siguen en la biblioteca" in page
