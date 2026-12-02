from __future__ import annotations

from algrano.models import Point, Segment, Summary, Transcript
from algrano.render import format_timestamp, render_markdown

URL = "https://www.youtube.com/watch?v=abcdefghijk"


def _transcript(origin: str = "manual", segments: list[Segment] | None = None) -> Transcript:
    if segments is None:
        segments = [
            Segment(id=1, start_ms=0, text="Hola"),
            Segment(id=2, start_ms=61_999, text="Mundo"),
            Segment(id=3, start_ms=3_725_000, text="Final"),
        ]
    return Transcript(
        video_id="abcdefghijk",
        title="Un vídeo",
        url=URL,
        lang="es",
        origin=origin,  # type: ignore[arg-type]
        segments=segments,
    )


def test_format_timestamp() -> None:
    assert format_timestamp(0) == "0:00"
    assert format_timestamp(61_999) == "1:01"
    assert format_timestamp(599_000) == "9:59"
    assert format_timestamp(3_600_000) == "1:00:00"
    assert format_timestamp(3_725_000) == "1:02:05"


def test_full_manual_output_with_examples() -> None:
    summary = Summary(
        central_idea="Una idea central.",
        key_points=[
            Point(text="Primer punto", segment_ids=[2, 1]),
            Point(text="Segundo punto", segment_ids=[3]),
        ],
        examples=[Point(text="Un ejemplo", segment_ids=[2])],
    )
    expected = (
        "# Un vídeo\n"
        "\n"
        f"- Vídeo: {URL}\n"
        "- Pista: es · manual\n"
        "\n"
        "## Idea central\n"
        "Una idea central.\n"
        "\n"
        "## Puntos clave\n"
        f"1. Primer punto ([0:00]({URL}&t=0s), [1:01]({URL}&t=61s))\n"
        f"2. Segundo punto ([1:02:05]({URL}&t=3725s))\n"
        "\n"
        "## Ejemplos\n"
        f"- Un ejemplo ([1:01]({URL}&t=61s))\n"
    )
    assert render_markdown(_transcript(), summary) == expected


def test_auto_track_adds_warning_and_no_examples_section() -> None:
    summary = Summary(
        central_idea="Idea.",
        key_points=[Point(text="Punto", segment_ids=[1])],
        examples=[],
    )
    result = render_markdown(_transcript(origin="auto"), summary)
    assert "- Pista: es · automática\n\n> Aviso: resumen basado en subtítulos automáticos" in result
    assert "## Ejemplos" not in result
    assert result.endswith(f"1. Punto ([0:00]({URL}&t=0s))\n")


def test_single_trailing_newline() -> None:
    summary = Summary(central_idea="Idea.", key_points=[])
    result = render_markdown(_transcript(), summary)
    assert result.endswith("## Puntos clave\n")
    assert not result.endswith("\n\n")


def test_link_uses_floor_seconds_and_hour_format() -> None:
    summary = Summary(central_idea="I", key_points=[Point(text="P", segment_ids=[1])])
    segments = [Segment(id=1, start_ms=61_999, text="x")]
    result = render_markdown(_transcript(segments=segments), summary)
    assert f"1. P ([1:01]({URL}&t=61s))" in result

    segments = [Segment(id=1, start_ms=3_600_000, text="x")]
    result = render_markdown(_transcript(segments=segments), summary)
    assert f"1. P ([1:00:00]({URL}&t=3600s))" in result


def test_multiple_ids_sorted_by_time_and_unknown_ids_skipped() -> None:
    summary = Summary(
        central_idea="I",
        key_points=[Point(text="P", segment_ids=[3, 99, 1, 3])],
    )
    result = render_markdown(_transcript(), summary)
    assert f"1. P ([0:00]({URL}&t=0s), [1:02:05]({URL}&t=3725s))\n" in result


def test_point_without_valid_ids_has_no_parentheses() -> None:
    summary = Summary(central_idea="I", key_points=[Point(text="Solo", segment_ids=[42])])
    result = render_markdown(_transcript(), summary)
    assert result.endswith("1. Solo\n")


def test_multiline_title_is_flattened() -> None:
    transcript = _transcript()
    transcript.title = "Línea uno\nLínea dos"
    summary = Summary(central_idea="I", key_points=[])
    assert render_markdown(transcript, summary).startswith("# Línea uno Línea dos\n")


def test_nearby_citations_collapse_into_one_link() -> None:
    segments = [
        Segment(id=i, start_ms=ms, text=f"s{i}")
        for i, ms in enumerate([0, 2_000, 4_000, 31_000, 100_000, 101_000], start=1)
    ]
    summary = Summary(
        central_idea="I", key_points=[Point(text="P", segment_ids=[1, 2, 3, 4, 5, 6])]
    )
    md = render_markdown(_transcript(segments=segments), summary)
    assert f"1. P ([0:00]({URL}&t=0s), [1:40]({URL}&t=100s))" in md


def test_overview_section_order_links_and_paragraphs() -> None:
    summary = Summary(
        central_idea="Idea.",
        key_points=[Point(text="Clave", segment_ids=[1])],
        overview=[
            Point(text="Primer párrafo", segment_ids=[2]),
            Point(text="Segundo párrafo", segment_ids=[3]),
        ],
    )
    out = render_markdown(_transcript(), summary)
    assert out.index("## Idea central") < out.index("## Resumen") < out.index("## Puntos clave")
    assert (
        "## Resumen\n"
        f"Primer párrafo ([1:01]({URL}&t=61s))\n"
        "\n"
        f"Segundo párrafo ([1:02:05]({URL}&t=3725s))\n"
        "\n"
        "## Puntos clave"
    ) in out


def test_overview_section_omitted_when_empty() -> None:
    summary = Summary(central_idea="Idea.", key_points=[Point(text="Clave", segment_ids=[1])])
    assert summary.overview == []
    assert "## Resumen" not in render_markdown(_transcript(), summary)


def test_labels_header_lines() -> None:
    from algrano.models import Labels

    summary = Summary(central_idea="Idea.", key_points=[Point(text="Clave", segment_ids=[1])])
    labels = Labels(category="Gastronomía", tags=["pasta", "salsa-de-tomate"])
    md = render_markdown(_transcript(), summary, labels=labels)
    assert (
        f"- Vídeo: {URL}\n- Pista: es · manual\n- Categoría: Gastronomía\n"
        "- Etiquetas: #pasta #salsa-de-tomate\n"
    ) in md
    plain = render_markdown(_transcript(), summary, labels=Labels(category=None, tags=[]))
    assert "Categoría" not in plain and "Etiquetas" not in plain
    assert plain == render_markdown(_transcript(), summary)
