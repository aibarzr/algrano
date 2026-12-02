from __future__ import annotations

from algrano import storage
from algrano.index import render_index, write_index
from algrano.labels import ChannelProfile


def _video(video_id: str, **overrides) -> dict:
    base = {
        "video_id": video_id,
        "title": f"Vídeo {video_id}",
        "url": f"https://www.youtube.com/watch?v={video_id}",
        "upload_date": None,
        "order": 0,
        "status": "pending",
        "reason": None,
        "summary_file": None,
        "central_idea": None,
        "updated_at": "2026-12-01T10:00:00Z",
    }
    base.update(overrides)
    return base


def _catalog(videos: list[dict], channel_url: str | None = "https://www.youtube.com/@x") -> dict:
    return {
        "channel_id": "UC1",
        "channel_name": "Canal",
        "channel_url": channel_url,
        "updated_at": "2026-12-01T10:00:00Z",
        "videos": {v["video_id"]: v for v in videos},
    }


def test_full_output_with_mixed_statuses():
    catalog = _catalog(
        [
            _video(
                "a",
                title="Primero",
                upload_date="20240105",
                order=1,
                status="summarized",
                summary_file="primero.md",
                central_idea="Idea uno",
            ),
            _video(
                "b",
                title="Segundo",
                upload_date="20240301",
                order=2,
                status="summarized",
                summary_file="segundo.md",
                central_idea="Idea dos",
            ),
            _video("c", title="Pendiente", upload_date="20240201", order=3),
            _video(
                "d",
                title="Sin subs",
                upload_date="20230101",
                order=4,
                status="no_subtitles",
                reason="sin pistas",
            ),
            _video(
                "e",
                title="Roto",
                url="https://www.youtube.com/watch?v=e",
                order=5,
                status="failed",
                reason="HTTP 429",
            ),
        ]
    )
    expected = (
        "# Canal\n"
        "\n"
        "https://www.youtube.com/@x\n"
        "\n"
        "Resumidos: 2 · Pendientes: 1 · Sin subtítulos: 1 · Fallidos: 1\n"
        "\n"
        "## Resúmenes\n"
        "\n"
        "- **[Segundo](segundo.md)** · 2024-03-01 — Idea dos\n"
        "- **[Primero](primero.md)** · 2024-01-05 — Idea uno\n"
        "\n"
        "## Sin resumen\n"
        "\n"
        "| Vídeo | Fecha | Estado | Categoría | Motivo |\n"
        "|---|---|---|---|---|\n"
        "| [Pendiente](https://www.youtube.com/watch?v=c) | 2024-02-01 | pendiente |  |  |\n"
        "| [Sin subs](https://www.youtube.com/watch?v=d) | 2023-01-01 "
        "| sin subtítulos |  | sin pistas |\n"
        "| [Roto](https://www.youtube.com/watch?v=e) | fecha desconocida "
        "| fallido |  | HTTP 429 |\n"
    )
    assert render_index("Canal", catalog) == expected


def test_ordering_unknown_dates_and_ties():
    catalog = _catalog(
        [
            _video(
                "x", title="Sin fecha tardía", order=1, status="summarized", summary_file="x.md"
            ),
            _video(
                "y",
                title="Mismo día B",
                upload_date="20240101",
                order=9,
                status="summarized",
                summary_file="y.md",
            ),
            _video(
                "z",
                title="Mismo día A",
                upload_date="20240101",
                order=3,
                status="summarized",
                summary_file="z.md",
            ),
            _video(
                "w",
                title="Más nuevo",
                upload_date="20240601",
                order=7,
                status="summarized",
                summary_file="w.md",
            ),
            _video("v", title="Sin fecha", order=0, status="summarized", summary_file="v.md"),
        ]
    )
    text = render_index("Canal", catalog)
    summaries = [line for line in text.splitlines() if line.startswith("- **")]
    assert [line.split("](")[1].split(")")[0] for line in summaries] == [
        "w.md",
        "z.md",
        "y.md",
        "v.md",
        "x.md",
    ]
    assert "· fecha desconocida\n" in summaries[-1] + "\n"


def test_empty_catalog():
    text = render_index("Canal", _catalog([], channel_url=None))
    assert text == (
        "# Canal\n\n"
        "Resumidos: 0 · Pendientes: 0 · Sin subtítulos: 0 · Fallidos: 0\n\n"
        "_Todavía no hay vídeos en el catálogo._\n"
    )


def test_omits_channel_url_when_absent_and_empty_sections():
    catalog = _catalog([_video("a", status="summarized", summary_file="a.md")], channel_url=None)
    text = render_index("Canal", catalog)
    assert "## Sin resumen" not in text
    assert text.startswith("# Canal\n\nResumidos: 1 ")


def test_escapes_pipes_newlines_and_brackets():
    catalog = _catalog(
        [
            _video(
                "a",
                title="Con [corchetes] y | barra",
                upload_date="20240101",
                status="summarized",
                summary_file="con.md",
                central_idea="Línea uno\nLínea dos",
            ),
            _video(
                "b",
                title="Título [raro]\nen dos líneas",
                url="https://www.youtube.com/watch?v=b",
                status="failed",
                reason="error | código\nmotivo",
            ),
        ]
    )
    text = render_index("Canal", catalog)
    assert (
        "- **[Con \\[corchetes\\] y | barra](con.md)** · 2024-01-01 — Línea uno Línea dos\n" in text
    )
    assert (
        "| [Título \\[raro\\] en dos líneas](https://www.youtube.com/watch?v=b) | "
        "fecha desconocida | fallido |  | error \\| código motivo |\n"
    ) in text


def test_summarized_without_central_idea_shows_title_and_date():
    catalog = _catalog(
        [
            _video(
                "a",
                title="Solo título",
                upload_date="20240202",
                status="summarized",
                summary_file="solo.md",
            )
        ]
    )
    text = render_index("Canal", catalog)
    assert "- **[Solo título](solo.md)** · 2024-02-02\n" in text


def test_summary_file_is_url_encoded():
    catalog = _catalog(
        [_video("a", title="Con espacio", status="summarized", summary_file="con espacio (1).md")]
    )
    text = render_index("Canal", catalog)
    assert "](con%20espacio%20%281%29.md)" in text


def test_write_index_writes_channel_index_and_returns_path(tmp_path):
    channel_dir = tmp_path / "canal"
    catalog = _catalog([_video("a", status="pending")])
    path = write_index(channel_dir, "Canal", catalog)
    assert path == channel_dir / "_indice.md"
    assert path == storage.index_path(channel_dir)
    assert path.read_text(encoding="utf-8") == render_index("Canal", catalog)
    assert sorted(p.name for p in channel_dir.iterdir()) == ["_indice.md"]


def test_category_column_and_profile_lines():
    catalog = _catalog(
        [
            _video("a", category="Tecnología"),
            _video("b"),
            _video("c", status="summarized", summary_file="c.md", category="Ciencia"),
        ]
    )
    profile = ChannelProfile(
        dominant="Tecnología", share=7, n=10, pivot={"category": "Cocina", "count": 3}
    )
    text = render_index("Canal", catalog, profile)
    assert "| Vídeo | Fecha | Estado | Categoría | Motivo |" in text
    assert "| pendiente | Tecnología |  |" in text
    assert "| pendiente |  |  |" in text
    assert "Temática habitual: Tecnología (7 de 10)" in text
    assert "Posible cambio de temática: últimos vídeos sobre Cocina" in text
    assert "Ciencia" in text


def test_no_profile_no_lines():
    text = render_index("Canal", _catalog([_video("a")]))
    assert "Temática habitual" not in text
    text = render_index("Canal", _catalog([_video("a")]), ChannelProfile())
    assert "Temática habitual" not in text and "Posible cambio" not in text
