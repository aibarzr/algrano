from pathlib import Path

import pytest

from algrano.models import Segment, Track, VideoError, VideoMeta
from algrano.transcript import build_transcript, parse_json3

FIXTURES = Path(__file__).parent / "fixtures"


def load(name: str) -> bytes:
    return (FIXTURES / name).read_bytes()


def test_manual_texts_ids_and_starts() -> None:
    segs = parse_json3(load("json3_manual.json"))
    assert [(s.id, s.start_ms, s.text) for s in segs] == [
        (1, 1200, "Hola a todos, bienvenidos al canal."),
        (2, 4500, "Hoy hablamos de Python."),
        (3, 5000, "Empezamos."),
        (4, 9500, "Empezamos."),  # repetición posterior fuera del intervalo: se conserva
    ]


def test_manual_accepts_str_input() -> None:
    assert len(parse_json3(load("json3_manual.json").decode())) == 4


def test_auto_dedup_and_ordering() -> None:
    segs = parse_json3(load("json3_auto.json"))
    assert [(s.id, s.start_ms, s.text) for s in segs] == [
        (1, 160, "hoy vamos a ver"),
        (2, 4760, "cómo funciona"),  # sufijo: tStartMs 4160 + tOffsetMs 600
        (3, 6200, "esto es importante"),
        (4, 8500, "y"),  # llegó desordenado, queda ordenado
        (5, 9000, "no, no"),
        (6, 20000, "no, no"),  # repetición legítima
    ]


def test_ids_are_sequential_and_starts_sorted() -> None:
    segs = parse_json3(load("json3_auto.json"))
    assert [s.id for s in segs] == list(range(1, len(segs) + 1))
    assert [s.start_ms for s in segs] == sorted(s.start_ms for s in segs)


def test_empty_and_window_events_removed() -> None:
    data = (
        '{"events": [{"tStartMs": 0, "id": 1}, {"tStartMs": 5, "segs": [{"utf8": "\\n"}]},'
        ' {"tStartMs": 9, "segs": []}]}'
    )
    assert parse_json3(data) == []


@pytest.mark.parametrize(
    "bad", ["not json", b"\xff\xfe", "[]", '{"foo": 1}', '{"events": 3}', "null"]
)
def test_invalid_input_raises(bad: bytes | str) -> None:
    with pytest.raises(VideoError):
        parse_json3(bad)


def test_build_transcript() -> None:
    meta = VideoMeta(
        "abcdefghijk", "Título", "https://www.youtube.com/watch?v=abcdefghijk", "UC1", "Canal"
    )
    track = Track("es", "auto", "http://x")
    segs = [Segment(1, 0, "hola")]
    t = build_transcript(meta, track, segs)
    assert (t.video_id, t.title, t.url, t.lang, t.origin) == (
        "abcdefghijk",
        "Título",
        meta.url,
        "es",
        "auto",
    )
    assert t.segments == segs
