import json
import os

import pytest

from algrano import storage
from algrano.models import Track, VideoMeta
from algrano.storage import Store, read_json, write_atomic, write_json


def test_atomic_write_replaces_and_leaves_no_temp(tmp_path):
    path = tmp_path / "a" / "f.txt"
    write_atomic(path, "uno")
    write_atomic(path, "dos ñ")
    assert path.read_text(encoding="utf-8") == "dos ñ"
    assert [p.name for p in path.parent.iterdir()] == ["f.txt"]


def test_atomic_write_failure_keeps_old_content(tmp_path, monkeypatch):
    path = tmp_path / "f.txt"
    write_atomic(path, "viejo")

    def boom(*args, **kwargs):
        raise OSError("fallo")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        write_atomic(path, "nuevo")
    assert path.read_text() == "viejo"
    assert [p.name for p in tmp_path.iterdir()] == ["f.txt"]


def test_json_roundtrip(tmp_path):
    path = tmp_path / "d.json"
    assert read_json(path) is None
    write_json(path, {"a": "ñ"})
    assert read_json(path) == {"a": "ñ"}
    assert "ñ" in path.read_text(encoding="utf-8")


def test_channel_slug(tmp_path):
    store = Store(tmp_path / "output")
    d = store.channel_dir("UC1", "Mi Canal")
    assert d == tmp_path / "output" / "mi-canal"
    meta = json.loads(storage.channel_meta_path(d).read_text())
    assert meta == {"channel_id": "UC1", "name": "Mi Canal", "slug": "mi-canal", "videos": {}}


def test_channel_rename_reuses_folder(tmp_path):
    store = Store(tmp_path)
    d = store.channel_dir("UC1", "Mi Canal")
    assert store.channel_dir("UC1", "Otro Nombre") == d
    meta = read_json(storage.channel_meta_path(d))
    assert meta["name"] == "Otro Nombre"
    assert meta["slug"] == "mi-canal"


def test_same_name_different_channels(tmp_path):
    store = Store(tmp_path)
    assert store.channel_dir("UC1", "Mi Canal").name == "mi-canal"
    assert store.channel_dir("UC2", "Mi Canal").name == "mi-canal-2"


def test_channel_avoids_existing_plain_directory(tmp_path):
    (tmp_path / "mi-canal").mkdir()
    assert Store(tmp_path).channel_dir("UC1", "Mi Canal").name == "mi-canal-2"


def test_video_slugs(tmp_path):
    store = Store(tmp_path)
    ch = store.channel_dir("UC1", "Mi Canal")
    assert store.video_slug(ch, "v1", "Vídeo guay de IA") == "video-guay-de-ia"
    assert store.video_slug(ch, "v2", "Vídeo guay de IA") == "video-guay-de-ia-2"
    assert store.video_slug(ch, "v1", "Título nuevo") == "video-guay-de-ia"
    assert read_json(storage.channel_meta_path(ch))["videos"] == {
        "v1": "video-guay-de-ia",
        "v2": "video-guay-de-ia-2",
    }


def test_fallbacks(tmp_path):
    store = Store(tmp_path)
    ch = store.channel_dir("UC1", "!!!")
    assert ch.name == "canal"
    assert store.channel_dir("UC2", "???").name == "canal-2"
    assert store.video_slug(ch, "v1", "***") == "video"
    assert store.video_slug(ch, "v2", "***") == "video-2"


def test_reserved_index_slug(tmp_path):
    store = Store(tmp_path)
    ch = store.channel_dir("UC1", "C")
    assert store.video_slug(ch, "v1", "_indice") == "indice"


def test_paths_and_find_video(tmp_path):
    store = Store(tmp_path)
    ch = store.channel_dir("UC1", "Mi Canal")
    slug = store.video_slug(ch, "v1", "Vídeo guay de IA")
    track = Track(lang="es", origin="manual", url="http://x")
    td = store.track_dir(ch, slug, track)
    assert store.video_dir(ch, slug) == tmp_path / "mi-canal/.algrano/video-guay-de-ia"
    assert td == tmp_path / "mi-canal/.algrano/video-guay-de-ia/es-manual"
    assert store.visible_summary_path(ch, slug) == tmp_path / "mi-canal/video-guay-de-ia.md"
    assert storage.catalog_path(ch) == ch / ".algrano" / "catalog.json"
    assert storage.index_path(ch) == ch / "_indice.md"
    assert storage.subtitles_path(td) == td / "subtitles.json3"
    assert storage.transcript_path(td) == td / "transcript.json"
    assert storage.summary_json_path(td) == td / "summary.json"
    assert storage.track_markdown_path(td, slug) == td / "video-guay-de-ia.md"

    meta = VideoMeta(video_id="v1", title="T", url="u", channel_id="UC1", channel_name="Mi Canal")
    store.save_video_meta(ch, slug, meta)
    saved = read_json(store.video_dir(ch, slug) / "video.json")
    assert saved["slug"] == slug and saved["video_id"] == "v1"

    assert store.find_video("v1") == (ch, slug)
    assert store.find_video("nope") is None
    assert Store(tmp_path / "missing").find_video("v1") is None


def test_summary_tracks_orders_by_mtime(tmp_path):
    store = Store(tmp_path)
    cdir = tmp_path / "c"
    vdir = store.video_dir(cdir, "v")
    for key, mtime in (("es-auto", 100), ("es-manual", 200), ("en-auto", 50)):
        path = vdir / key / "summary.json"
        write_json(path, {})
        os.utime(path, (mtime, mtime))
    (vdir / "sin-resumen").mkdir()
    assert store.summary_tracks(cdir, "v") == [
        ("es-manual", 200.0),
        ("es-auto", 100.0),
        ("en-auto", 50.0),
    ]
    assert store.summary_tracks(cdir, "otro") == []


def test_label_paths_and_global_dir_not_a_channel(tmp_path):
    assert storage.labels_path(tmp_path / "v").name == "labels.json"
    path = storage.taxonomy_path(tmp_path)
    assert path == tmp_path / ".algrano" / "taxonomy.json"
    write_json(path, {"categories": []})
    store = Store(tmp_path)
    assert store.channels() == []
    cdir = store.channel_dir("UC1", "Canal")
    assert [d for d, _ in store.channels()] == [cdir]
