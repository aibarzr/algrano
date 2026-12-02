from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from algrano.models import Point, Segment, Summary, Track, Transcript, VideoMeta
from algrano.storage import (
    Store,
    catalog_path,
    summary_json_path,
    transcript_path,
    write_atomic,
    write_json,
)
from algrano.web import library
from algrano.web.app import create_app

CHANNEL_URL = "https://www.youtube.com/@demo"


def _video(store, cdir, vid, title, date, *, tracks, overview=True, visible=True):
    slug = store.video_slug(cdir, vid, title)
    url = f"https://www.youtube.com/watch?v={vid}"
    meta = VideoMeta(
        vid, title, url, "UC1", "Demo", date, 125, [Track(lg, o, "u") for lg, o in tracks]
    )
    store.save_video_meta(cdir, slug, meta)
    for i, (lang, origin) in enumerate(tracks):
        tdir = store.track_dir(cdir, slug, Track(lang, origin, "u"))
        segs = [
            Segment(1, 0, "hola"),
            Segment(2, 65_000, "mundo <b>x</b>"),
            Segment(3, 200_000, "fin"),
        ]
        write_json(transcript_path(tdir), Transcript(vid, title, url, lang, origin, segs).to_dict())
        summary = Summary(
            central_idea=f"Idea {vid} {origin}",
            key_points=[Point("Punto uno", [2])],
            examples=[Point("Ejemplo", [1])],
            overview=[Point("Párrafo uno", [2])] if overview else [],
        )
        write_json(summary_json_path(tdir), summary.to_dict())
        os.utime(summary_json_path(tdir), (1000 + i, 1000 + i))
    if visible:
        write_atomic(store.visible_summary_path(cdir, slug), "# md")
    return slug


@pytest.fixture
def client(tmp_path):
    root = tmp_path / "output"
    store = Store(root)
    cdir = store.channel_dir("UC1", "Demo")
    _video(store, cdir, "aaaaaaaaaaa", "Video Uno", "20260102", tracks=[("es", "manual")])
    _video(
        store,
        cdir,
        "bbbbbbbbbbb",
        "Video Legacy",
        "20250101",
        tracks=[("en", "auto")],
        overview=False,
    )
    _video(
        store,
        cdir,
        "ccccccccccc",
        "Video Dos",
        "20260301",
        tracks=[("es", "manual"), ("en", "auto")],
    )
    # standalone: en canal.json pero no en el catálogo
    _video(store, cdir, "ddddddddddd", "Suelto", "20240101", tracks=[("es", "manual")])
    write_json(
        catalog_path(cdir),
        {
            "channel_url": CHANNEL_URL,
            "updated_at": "2026-12-01T10:00:00+00:00",
            "videos": {
                "aaaaaaaaaaa": {
                    "title": "Video Uno",
                    "upload_date": "20260102",
                    "status": "summarized",
                    "central_idea": "Idea aaaaaaaaaaa manual",
                },
                "bbbbbbbbbbb": {
                    "title": "Video Legacy",
                    "upload_date": "20250101",
                    "status": "summarized",
                },
                "ccccccccccc": {
                    "title": "Video Dos",
                    "upload_date": "20260301",
                    "status": "summarized",
                },
                "eeeeeeeeeee": {
                    "title": "Fallido",
                    "upload_date": "20260201",
                    "status": "failed",
                    "reason": "boom <script>",
                },
                "fffffffffff": {"title": "Pendiente", "upload_date": None, "status": "pending"},
                "ggggggggggg": {
                    "title": "Sin subs",
                    "upload_date": "20260115",
                    "status": "no_subtitles",
                },
            },
        },
    )
    return TestClient(create_app(root))


def test_list_channels(client):
    channels = library.list_channels(Store(client.app.state.output))
    assert len(channels) == 1
    c = channels[0]
    assert c["slug"] == "demo" and c["url"] == CHANNEL_URL
    assert c["counts"] == {"summarized": 4, "pending": 1, "no_subtitles": 1, "failed": 1}
    assert c["total"] == 7


def test_home(client):
    html = client.get("/").text
    assert "Demo" in html and "/c/demo" in html
    assert "Últimos resúmenes" in html
    assert "/c/demo/video-dos" in html


def test_home_has_command_bar(client):
    html = client.get("/").text
    assert 'action="/trabajos"' in html and 'name="url"' in html
    assert "Condensa un vídeo o un canal" in html
    assert "RESUMIDOS" in html and 'class="progress' in html


def test_search(client):
    html = client.get("/?q=VIDEO uno").text
    assert "/c/demo/video-uno" in html
    assert "Sin resultados" in client.get("/?q=zzzz").text


def test_channel_sorted_unknown_last(client):
    html = client.get("/c/demo").text
    table = html.split("<table")[1]
    order = [table.index(t) for t in ("Video Dos", "Fallido", "Sin subs", "Video Uno", "Pendiente")]
    assert order == sorted(order)
    assert table.index("Suelto") < table.index("Pendiente")
    assert "Procesar nuevos" in html and "Reintentar pendientes y fallidos" in html
    assert CHANNEL_URL in html and "/harness-selector" in html
    assert "boom &lt;script&gt;" in html


def test_channel_filter(client):
    html = client.get("/c/demo?estado=failed").text
    assert "Fallido" in html and "Video Dos" not in html.split("<table")[1]
    assert "No hay vídeos" not in html
    assert "Video Uno" in client.get("/c/demo?estado=bogus").text


def test_channel_chips(client):
    html = client.get("/c/demo?estado=failed").text
    assert 'class="chip active" href="/c/demo?estado=failed"' in html
    assert 'class="chip" href="/c/demo"' in html
    assert "badge badge-failed" in html
    assert '<details class="options">' in html


def test_video_page(client):
    html = client.get("/c/demo/video-uno").text
    assert 'data-video-id="aaaaaaaaaaa"' in html
    assert "Idea aaaaaaaaaaa manual" in html
    assert "Párrafo uno" in html and "Punto uno" in html and "Ejemplo" in html
    assert 'data-seconds="65"' in html and "1:05" in html and "t=65s" in html
    assert "mundo &lt;b&gt;x&lt;/b&gt;" in html
    assert "chip-ts" in html
    assert 'class="seg cited"' in html and 'class="seg"' in html
    assert 'name="refresh_summary" value="1"' in html and 'name="lang" value="es"' in html
    assert "antiguo" not in html and "automática" not in html
    assert 'hx-get="/harness-selector"' in html


def test_read_minutes(client):
    store = Store(client.app.state.output)
    detail = library.video_detail(store, "demo", "video-uno")
    assert detail["read_minutes"] == 1
    assert detail["duration_label"] == "2m"
    assert "1m lectura" in client.get("/c/demo/video-uno").text
    # 230 palabras exactas = 1 min; 231 = 2 min
    tdir = store.track_dir(
        store.channel_dir("UC1", "Demo"), "video-uno", Track("es", "manual", "u")
    )
    for words, expected in ((229, 1), (231, 2)):
        write_json(
            summary_json_path(tdir),
            Summary(central_idea=" ".join(["w"] * words), key_points=[], examples=[]).to_dict(),
        )
        assert library.video_detail(store, "demo", "video-uno")["read_minutes"] == expected


def test_legacy_and_auto(client):
    html = client.get("/c/demo/video-legacy").text
    assert "antiguo" in html and "subtítulos automáticos" in html


def test_track_switching(client):
    store = Store(client.app.state.output)
    detail = library.video_detail(store, "demo", "video-dos")
    assert detail["track"] == "en-auto"  # summary.json más reciente
    assert [t["key"] for t in detail["tracks"]] == ["en-auto", "es-manual"]
    assert "Idea ccccccccccc auto" in client.get("/c/demo/video-dos").text
    html = client.get("/c/demo/video-dos?pista=es-manual").text
    assert "Idea ccccccccccc manual" in html and "<select" in html
    assert "Idea ccccccccccc auto" not in client.get("/c/demo/video-dos?pista=es-manual").text
    # pista desconocida: cae en la por defecto
    assert "Idea ccccccccccc auto" in client.get("/c/demo/video-dos?pista=../x").text


def test_recent(client):
    recent = library.recent_summaries(Store(client.app.state.output), 2)
    assert len(recent) == 2 and recent[0]["mtime"] >= recent[1]["mtime"]


@pytest.mark.parametrize(
    "path",
    ["/c/nope", "/c/demo/nope", "/c/nope/video-uno", "/c/demo/..%2f..%2fx", "/c/%2e%2e/video-uno"],
)
def test_404(client, path):
    assert client.get(path).status_code == 404


def test_traversal_functions(client):
    store = Store(client.app.state.output)
    assert library.channel_videos(store, "../demo") is None
    assert library.video_detail(store, "demo", "../demo") is None
