from __future__ import annotations

from fastapi.testclient import TestClient

from algrano import cli
from algrano.models import Point, Segment, Transcript
from algrano.render import point_links
from algrano.web.app import create_app


def _client(tmp_path):
    return TestClient(create_app(tmp_path / "output"))


def test_index_ok(tmp_path):
    response = _client(tmp_path).get("/")
    assert response.status_code == 200
    assert "Biblioteca" in response.text
    assert _client(tmp_path).get("/static/app.css").status_code == 200


def test_post_foreign_origin_rejected(tmp_path):
    response = _client(tmp_path).post("/nuevo", headers={"Origin": "http://evil.example"})
    assert response.status_code == 403


def test_post_foreign_host_rejected(tmp_path):
    assert _client(tmp_path).post("/nuevo", headers={"Host": "evil.example"}).status_code == 403


def test_post_local_origin_passes_middleware(tmp_path):
    response = _client(tmp_path).post(
        "/nuevo", headers={"Origin": "http://localhost:8765", "Host": "localhost:8765"}
    )
    assert response.status_code != 403


def test_point_links_cluster():
    transcript = Transcript(
        video_id="abc",
        title="t",
        url="https://www.youtube.com/watch?v=abc",
        lang="es",
        origin="manual",
        segments=[Segment(1, 5_000, "a"), Segment(2, 20_000, "b"), Segment(3, 70_000, "c")],
    )
    links = point_links(transcript, Point("x", [3, 1, 2, 99]))
    assert [(label, seconds) for label, seconds, _ in links] == [("0:05", 5), ("1:10", 70)]
    assert links[0][2].endswith("&t=5s")


def test_ui_dispatch(monkeypatch, tmp_path):
    calls = {}
    import algrano.web.app as web_app

    monkeypatch.setattr(web_app, "serve", lambda *a: calls.setdefault("args", a))
    assert cli.main(["ui", "--output", str(tmp_path), "--port", "9000", "--no-browser"]) == 0
    assert calls["args"] == (tmp_path, None, 9000, False)


def test_labels_post_foreign_origin_rejected(tmp_path):
    response = _client(tmp_path).post(
        "/c/x/y/etiquetas",
        data={"category": "A"},
        headers={"Origin": "http://evil.example", "Host": "localhost:8765"},
    )
    assert response.status_code == 403


def test_missing_channel_renders_html_404(tmp_path):
    response = _client(tmp_path).get("/c/no-existe")
    assert response.status_code == 404
    assert "text/html" in response.headers["content-type"]
    assert "Canal no encontrado" in response.text
    assert "Volver a la biblioteca" in response.text


def test_detect_echoes_limit(tmp_path):
    r = _client(tmp_path).get(
        "/nuevo/detectar", params={"url": "https://www.youtube.com/@canal", "limit": "7"}
    )
    assert 'value="7"' in r.text


def test_jobs_empty_state_copy(tmp_path):
    r = _client(tmp_path).get("/trabajos")
    assert "No hay trabajos en esta sesión." in r.text
    assert "Ir a la biblioteca" in r.text
