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
    assert "resumidos" in html and "4 de 7 resumidos" in html and 'class="progress' not in html


def test_search(client):
    html = client.get("/?q=VIDEO uno").text
    assert "/c/demo/video-uno" in html
    assert "Sin resultados" in client.get("/?q=zzzz").text


def test_channel_summarized_first(client):
    table = client.get("/c/demo").text.split("<table")[1]
    names = ("Video Dos", "Video Uno", "Video Legacy", "Suelto", "Fallido", "Sin subs", "Pendiente")
    order = [table.index(n) for n in names]
    assert order == sorted(order)


def test_channel_sorted_unknown_last(client):
    html = client.get("/c/demo?orden=fecha").text
    table = html.split("<table")[1]
    order = [table.index(t) for t in ("Video Dos", "Fallido", "Sin subs", "Video Uno", "Pendiente")]
    assert order == sorted(order)
    assert table.index("Suelto") < table.index("Pendiente")
    assert "Actualizar canal" in html and "Reintentar pendientes y fallidos" not in html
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
    assert 'aria-label="Reproducir desde 1:05"' in html and "Subtítulos manuales en español" in html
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
    assert recent[0]["summarized_label"]


def test_subtitle_label_maps_codes():
    assert library.subtitle_label("es", True) == "Subtítulos automáticos en español"
    assert library.subtitle_label("en-US", False) == "Subtítulos manuales en inglés"
    assert library.subtitle_label("ja", False) == "Subtítulos manuales en ja"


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


# ---- categorías y etiquetas ----

LOCAL = {"Host": "localhost:8765", "Origin": "http://localhost:8765"}


@pytest.fixture
def labeled(client):
    from algrano.labels import write_labels
    from algrano.models import Labels

    store = Store(client.app.state.output)
    cdir = store.channel_dir("UC1", "Demo")
    write_labels(store, cdir, "video-uno", Labels("Tecnología", ["python", "ia"], "auto"))
    write_labels(store, cdir, "video-dos", Labels("Tecnología", ["python"], "auto"))
    write_labels(
        store,
        cdir,
        "video-legacy",
        Labels("Cocina", ["pasta", "ia", "a", "b"], "manual", channel_fit="excepcion"),
    )
    return client


def _rows(store):
    return {r["slug"]: r for r in library.channel_videos(store, "demo")["videos"]}


def test_rows_have_labels_from_labels_json(labeled):
    row = _rows(Store(labeled.app.state.output))["video-uno"]
    assert row["category"] == "Tecnología" and row["tags"] == ["python", "ia"]
    legacy = _rows(Store(labeled.app.state.output))["video-legacy"]
    assert legacy["tags_shown"] == ["pasta", "ia", "a"]
    assert _rows(Store(labeled.app.state.output))["suelto"]["category"] is None


def test_rows_prefer_catalog(labeled):
    store = Store(labeled.app.state.output)
    cdir = store.channel_dir("UC1", "Demo")
    from algrano.storage import read_json

    cat = read_json(catalog_path(cdir))
    cat["videos"]["aaaaaaaaaaa"].update({"category": "Otra", "tags": ["x"]})
    write_json(catalog_path(cdir), cat)
    row = _rows(store)["video-uno"]
    assert row["category"] == "Otra" and row["tags"] == ["x"]


def test_list_categories_and_tags(labeled):
    store = Store(labeled.app.state.output)
    cats = library.list_categories(store)
    assert [(c["name"], c["slug"], c["count"]) for c in cats] == [
        ("Tecnología", "tecnologia", 2),
        ("Cocina", "cocina", 1),
    ]
    tags = library.list_tags(store)
    assert tags[0] == {"tag": "ia", "count": 2} or tags[0] == {"tag": "python", "count": 2}
    assert {t["tag"]: t["count"] for t in tags}["pasta"] == 1
    assert len(library.list_tags(store, 2)) == 2


def test_videos_by_and_search(labeled):
    store = Store(labeled.app.state.output)
    assert {r["slug"] for r in library.videos_by(store, category="tecnologia")} == {
        "video-uno",
        "video-dos",
    }
    assert {r["slug"] for r in library.videos_by(store, category="Tecnología", tag="ia")} == {
        "video-uno"
    }
    assert library.videos_by(store, tag="nope") == []
    assert library.videos_by(store, tag="pasta")[0]["channel_slug"] == "demo"
    assert {r["slug"] for r in library.search(store, "PASTA")} == {"video-legacy"}
    assert {r["slug"] for r in library.search(store, "tecnologia")} == {"video-uno", "video-dos"}


def test_video_detail_labels(labeled):
    d = library.video_detail(Store(labeled.app.state.output), "demo", "video-legacy")
    assert d["labels"]["category"] == "Cocina" and d["labels"]["source"] == "manual"
    d = library.video_detail(Store(labeled.app.state.output), "demo", "suelto")
    assert d["labels"] is None


def test_home_filters(labeled):
    html = labeled.get("/?categoria=cocina").text
    results = html.split('id="results"')[1].split("</table>")[0]
    assert "/c/demo/video-legacy" in results and "/c/demo/video-uno" not in results
    assert 'aria-label="Quitar filtro categoría Cocina"' in html
    assert 'href="/?tag=pasta"' in html or "/?categoria=cocina&amp;tag=pasta" in html
    html = labeled.get("/?tag=python&q=dos").text
    results = html.split('id="results"')[1].split("</table>")[0]
    assert "video-dos" in results and "video-uno" not in results
    assert "/?categoria=tecnologia" in labeled.get("/").text


def test_filter_pages_redirect_to_explorer(labeled):
    r = labeled.get("/categoria/tecnologia?orden=titulo", follow_redirects=False)
    assert r.status_code == 307 and r.headers["location"] == "/?categoria=tecnologia&orden=titulo"
    r = labeled.get("/t/pasta", follow_redirects=False)
    assert r.headers["location"] == "/?tag=pasta"
    html = labeled.get("/categoria/tecnologia").text
    assert "/c/demo/video-uno" in html and "2 resultados" in html
    html = labeled.get("/t/pasta").text
    assert "#pasta" in html and "/c/demo/video-legacy" in html


def test_unknown_category_and_tag_show_notice(labeled):
    html = labeled.get("/categoria/inexistente")
    assert html.status_code == 200
    html = html.text
    assert "La categoría «inexistente» no existe" in html and 'href="/"' in html
    assert "Sin resultados" not in html
    html = labeled.get("/t/nada").text
    assert "La etiqueta «nada» no existe" in html and "0 resultados" in html
    html = labeled.get("/?tag=nada&q=video").text
    assert 'href="/?q=video"' in html
    assert "Quitar este filtro" in html


def test_active_filters_chips_remove_links_keep_query(labeled):
    html = labeled.get("/?q=dos&categoria=tecnologia&tag=python&orden=titulo").text
    assert 'aria-label="Quitar filtro categoría Tecnología"' in html
    assert 'aria-label="Quitar filtro etiqueta #python"' in html
    # sin categoría, conserva q y orden
    assert 'href="/?q=dos&amp;tag=python&amp;orden=titulo"' in html
    assert "Quitar todos" in html
    one = labeled.get("/?categoria=tecnologia").text
    assert "Quitar todos" not in one


def test_catalog_links_keep_query_and_sit_after_results_when_filtered(labeled):
    html = labeled.get("/?q=video").text
    assert "categoria=tecnologia&amp;q=video" in html or "q=video&amp;categoria=tecnologia" in html
    assert "en toda la biblioteca" in html
    filtered = labeled.get("/?categoria=tecnologia").text
    assert filtered.index('id="results"') < filtered.index('<dialog id="label-dialog"')
    assert 'class="label-dialog" aria-labelledby="label-dialog-title">' in filtered


def test_home_hides_recent_and_channels_when_active(labeled):
    home = labeled.get("/").text
    assert "Últimos resúmenes" in home and "Canales" in home
    assert home.index('id="lib-q"') < home.index("Últimos resúmenes")
    for url in ("/?q=video", "/?categoria=tecnologia"):
        html = labeled.get(url).text
        assert "Últimos resúmenes" not in html and 'lib-section-title">Canales' not in html


def test_live_search_pushes_url_and_sort_select(labeled):
    html = labeled.get("/?q=video").text
    assert 'hx-push-url="true"' in html
    assert 'id="lib-orden"' in html and 'value="relevancia" selected' in html
    assert ">Más recientes<" in html and ">Más antiguos<" in html and ">Título<" in html
    no_q = labeled.get("/?categoria=tecnologia").text
    assert 'value="relevancia"' not in no_q and 'value="fecha" selected' in no_q
    # sin JS: el formulario es un GET plano
    assert 'role="search" action="/" method="get"' in html


def test_empty_state_with_filters(labeled):
    html = labeled.get("/?q=zzzz&categoria=tecnologia&tag=python").text
    assert "Sin resultados para «zzzz» con estos filtros" in html
    assert "Quitar categoría Tecnología" in html and "Quitar etiqueta #python" in html
    assert 'href="/?q=zzzz"' in html and "Buscar en toda la biblioteca" in html
    plain = labeled.get("/?q=zzzz").text
    assert "Sin resultados para «zzzz»." in plain and "Buscar en toda la biblioteca" not in plain


def test_status_column_only_when_not_summarized(labeled):
    html = labeled.get("/?q=video").text
    has_col = 'class="lib-col-status"' in html
    shown = [r for r in library.search(Store(labeled.app.state.output), "video")]
    assert has_col == any(r["status"] != "summarized" for r in shown)
    assert 'class="lib-rowmeta' in html


def test_video_page_chips_and_form(labeled):
    html = labeled.get("/c/demo/video-legacy").text
    assert 'href="/?categoria=cocina"' in html and 'href="/?tag=pasta"' in html
    assert ">manual<" in html and "/etiquetas" in html
    assert "Sin clasificar" in labeled.get("/c/demo/suelto").text


def test_channel_page_labels_and_pivot(labeled):
    html = labeled.get("/c/demo").text
    assert 'href="/?categoria=tecnologia"' in html and 'href="/?tag=pasta"' in html
    assert "#pasta" in html
    assert "Posible cambio" not in html  # 1 excepción: por debajo del umbral


def test_channel_pivot_notice(labeled, monkeypatch):
    from algrano import labels as labels_mod

    monkeypatch.setattr(
        labels_mod,
        "channel_profile",
        lambda *a, **k: labels_mod.ChannelProfile(
            dominant="Tecnología", share=3, n=5, pivot={"category": "Cocina", "count": 3}
        ),
    )
    html = labeled.get("/c/demo").text
    assert "Posible cambio de temática" in html and "Cocina" in html


def test_post_labels_htmx(labeled):
    import json

    resp = labeled.post(
        "/c/demo/video-uno/etiquetas",
        data={"category": "Cocina", "new_category": "", "tags": "Pasta, #Receta"},
        headers={**LOCAL, "HX-Request": "true"},
    )
    assert resp.status_code == 200
    assert 'id="labels-block"' in resp.text and "#pasta" in resp.text
    store = Store(labeled.app.state.output)
    cdir = store.channel_dir("UC1", "Demo")
    data = json.loads((store.video_dir(cdir, "video-uno") / "labels.json").read_text("utf-8"))
    assert data["category"] == "Cocina" and data["source"] == "manual"
    assert "pasta" in data["tags"] and "receta" in data["tags"]


def test_post_labels_new_category_redirect(labeled):
    resp = labeled.post(
        "/c/demo/video-uno/etiquetas",
        data={"category": "Cocina", "new_category": "Viajes", "tags": ""},
        headers=LOCAL,
        follow_redirects=False,
    )
    assert resp.status_code == 303 and resp.headers["location"] == "/c/demo/video-uno"
    assert "Viajes" in {c["name"] for c in library.list_categories(Store(labeled.app.state.output))}


def test_post_labels_errors(labeled):
    bad = labeled.post(
        "/c/demo/video-uno/etiquetas",
        data={"category": "", "new_category": "  ", "tags": "x"},
        headers={**LOCAL, "HX-Request": "true"},
    )
    assert bad.status_code == 400 and "no puede estar vacía" in bad.text
    missing = labeled.post(
        "/c/demo/nope/etiquetas", data={"category": "A", "tags": ""}, headers=LOCAL
    )
    assert missing.status_code == 404


def test_post_labels_cross_origin_rejected(labeled):
    resp = labeled.post(
        "/c/demo/video-uno/etiquetas",
        data={"category": "Hack", "tags": ""},
        headers={"Host": "localhost:8765", "Origin": "http://evil.example"},
    )
    assert resp.status_code == 403


def test_labels_form_uses_datalist_and_tag_input(labeled):
    html = labeled.get("/c/demo/video-uno").text
    assert 'name="category"' in html and 'list="lbl-cats"' in html
    assert '<datalist id="lbl-cats">' in html
    assert 'name="new_category" value=""' in html and "<select id=\"lbl-category\"" not in html
    assert "data-tag-input" in html and 'name="tags"' in html and "/static/labels.js" in html


def test_relabel_buttons_on_pages(labeled):
    video = labeled.get("/c/demo/video-legacy").text
    assert 'action="/trabajos/reclasificar"' in video
    assert 'name="video" value="video-legacy"' in video
    assert 'name="force" value="1"' in video  # manual: pide confirmación y fuerza
    assert "data-confirm=" in video and 'id="confirm-dialog"' in video
    assert "onclick" not in video.split("relabel-form")[1][:600]
    auto = labeled.get("/c/demo/video-uno").text
    assert 'name="force"' not in auto
    channel = labeled.get("/c/demo").text
    assert 'name="canal" value="demo"' in channel
    assert "Etiquetar síntesis sin clasificar" in channel
    home = labeled.get("/").text
    assert 'action="/trabajos/reclasificar"' not in home  # la acción de biblioteca vive en Ajustes
    settings = labeled.get("/ajustes").text
    assert 'action="/trabajos/reclasificar"' in settings and "Reclasificar todo" in settings
    assert 'data-confirm-title="Reclasificar todo"' in settings and "confirm('" not in settings


def _big_channel(tmp_path, n=120):
    root = tmp_path / "output"
    store = Store(root)
    cdir = store.channel_dir("UC9", "Big")
    videos = {}
    for i in range(n):
        videos[f"v{i:010d}"] = {
            "title": f"Titulo {i:03d}",
            "upload_date": f"2025{1 + i // 28:02d}{1 + i % 28:02d}",
            "status": "pending" if i % 2 else "failed",
        }
    write_json(catalog_path(cdir), {"videos": videos})
    return TestClient(create_app(root))


def test_channel_pagination(tmp_path):
    c = _big_channel(tmp_path)
    p1 = c.get("/c/big").text
    assert p1.count("<tr>") == 51  # cabecera + 50
    assert "Página 1 de 3" in p1 and "pagina=2" in p1 and 'rel="prev"' not in p1
    assert "Todos (120)" in p1
    p3 = c.get("/c/big?pagina=3&estado=failed").text
    assert "Página 3 de 2" not in p3 and "Página 2 de 2" in p3  # acotada a la última
    assert "Fallido (60)" in p3 and "estado=failed" in p3
    assert 'rel="next"' not in p3
    assert "Página 1 de 3" in c.get("/c/big?pagina=abc").text
    assert "pagina" not in c.get("/c/big?pagina=2").text.split('rel="prev"')[0].split("<a")[-1]


def test_channel_sorting(tmp_path):
    c = _big_channel(tmp_path, 30)
    asc = c.get("/c/big?orden=-fecha").text.split("<table")[1]
    assert asc.index("Titulo 000") < asc.index("Titulo 029")
    assert 'aria-sort="ascending"' in asc.replace("\n", "") or "aria-sort" in asc
    desc = c.get("/c/big?orden=fecha").text.split("<table")[1]
    assert desc.index("Titulo 029") < desc.index("Titulo 000")
    assert 'aria-sort="descending"' in desc
    by_title = c.get("/c/big?orden=titulo").text
    table = by_title.split("<table")[1]
    assert table.index("Titulo 000") < table.index("Titulo 001")
    assert 'aria-sort="ascending"' in table and "orden=fecha" in by_title
    assert "orden=" not in c.get("/c/big?orden=zzz").text.split("<table")[1].split("</thead>")[1]


def test_filter_sorting_in_explorer(labeled):
    html = labeled.get("/?categoria=tecnologia&orden=titulo").text
    assert 'aria-sort="ascending"' in html
    table = html.split("<table")[1]
    assert table.index("Video Dos") < table.index("Video Uno")
    assert "categoria=tecnologia" in html and "orden=fecha" in html


def test_search_matches_title_category_and_tags_in_both_paths(labeled):
    store = Store(labeled.app.state.output)
    row = _rows(store)["video-uno"]
    cat, tag = row["category"], row["tags"][0]
    # sin filtros: coincide por categoría y etiqueta
    assert row["slug"] in labeled.get(f"/?q={cat}").text
    assert row["slug"] in labeled.get(f"/?q={tag}").text
    # con filtro activo: misma lógica (antes solo miraba el título)
    filt = f"/?categoria={row['category_slug']}"
    assert row["slug"] in labeled.get(f"{filt}&q={tag}").text
    assert row["slug"] in labeled.get(f"{filt}&q={cat}").text
    assert "Sin resultados" in labeled.get(f"{filt}&q=zzzz").text


def test_home_search_label_and_placeholder(client):
    html = client.get("/").text
    assert 'placeholder="Buscar vídeos por título, categoría o etiqueta…"' in html
    assert 'for="lib-q"' in html


def test_home_order_and_filters_panel(labeled):
    html = labeled.get("/").text
    marks = (
        "Condensa un vídeo",
        "Últimos resúmenes",
        '<h2 class="lib-section-title">Canales',
        "Filtrar por categoría o etiqueta",
    )
    pos = [html.index(s) for s in marks]
    assert pos[0] < pos[2]
    assert '<dialog id="label-dialog"' in html
    assert 'class="label-dialog" open' not in html  # cerrado al cargar
    assert 'data-open-dialog="label-dialog"' in html
    assert html.index('id="lib-q"') < html.index('data-open-dialog="label-dialog"')
    assert "CLASIFICACIÓN CON IA" not in html and "Etiquetar síntesis sin clasificar" not in html
    active = labeled.get("/?categoria=tecnologia").text
    assert '<dialog id="label-dialog"' in active
    assert '1<span class="sr-only"> activo</span>' in active


def test_recent_has_thumbnail(client):
    html = client.get("/").text
    assert "https://i.ytimg.com/vi/ccccccccccc/mqdefault.jpg" in html

def test_video_header_toolbar_and_reason_in_form(labeled):
    from algrano.labels import write_labels
    from algrano.models import Labels

    store = Store(labeled.app.state.output)
    cdir = store.channel_dir("UC1", "Demo")
    write_labels(
        store,
        cdir,
        "video-legacy",
        Labels("Cocina", ["a", "b", "c", "d", "e"], "auto", reason="Habla de pasta"),
    )
    html = labeled.get("/c/demo/video-legacy").text
    assert 'class="more-menu"' in html and 'id="regen-open"' in html
    assert 'class="chip chip-more"' in html and "+2" in html
    assert html.count("tag-extra") == 2
    # el motivo vive dentro del formulario de edición, no como texto suelto
    form = html[html.index('id="labels-form"') :]
    assert "Motivo de la clasificación:</strong> Habla de pasta" in form
    assert html.index("Habla de pasta") > html.index('id="labels-form"')


def test_transcript_search_and_backlinks_markup(labeled):
    html = labeled.get("/c/demo/video-uno").text
    assert 'id="transcript-q"' in html and "Buscar en la transcripción" in html
    assert 'id="transcript-count"' in html and "/static/transcript.js" in html
    assert html.count('class="seg-back"') == html.count('class="tblock cited"')
    assert 'class="badge badge-source"' not in html


def _big_labeled(tmp_path, n=120):
    root = tmp_path / "output"
    store = Store(root)
    cdir = store.channel_dir("UC9", "Big")
    videos = {
        f"v{i:010d}": {
            "title": f"Titulo {i:03d}",
            "upload_date": f"2025{1 + i // 28:02d}{1 + i % 28:02d}",
            "status": "pending",
            "category": "Redes",
            "tags": ["wifi"],
        }
        for i in range(n)
    }
    write_json(catalog_path(cdir), {"videos": videos})
    return TestClient(create_app(root))


def test_category_and_tag_filters_paginate(tmp_path, monkeypatch):
    c = _big_labeled(tmp_path)
    for path in ("/?categoria=redes", "/?tag=wifi"):
        p1 = c.get(path).text
        assert p1.count("<tr>") == 51 and "Página 1 de 3" in p1 and "120 resultados" in p1
        assert 'class="pager pager-top"' in p1
        p3 = c.get(f"{path}&pagina=3&orden=titulo").text
        assert p3.count("<tr>") == 21 and "Página 3 de 3" in p3 and "101–120 de 120" in p3
        assert "orden=titulo" in p3 and 'rel="next"' not in p3
        assert f'href="{path}&amp;orden=titulo"' in c.get(f"{path}&pagina=2&orden=titulo").text


def test_home_results_paginate_and_keep_filters(tmp_path):
    c = _big_labeled(tmp_path)
    html = c.get("/?categoria=redes&q=titulo&orden=titulo&pagina=2").text
    assert "Página 2 de 3" in html and html.count("<tr>") == 51
    assert "categoria=redes" in html and "q=titulo" in html and "pagina=3" in html
    assert "Página 1 de 3" in c.get("/?q=titulo").text


def test_fecha_filter_formats_short_spanish_dates():
    from datetime import date

    from algrano.web.timefmt import fecha

    assert fecha("2026-12-01T10:00:00+00:00") == "1 dic 2026"
    assert fecha("20260105") == "5 ene 2026"
    assert fecha(date(2026, 3, 9)) == "9 mar 2026"
    assert fecha(None) == "—" and fecha("x") == "—"


def test_home_forms_have_visible_labels_and_status_lines(client):
    html = client.get("/").text
    assert '<label for="url" class="command-label">' in html
    assert '<label for="lib-q" class="sr-only">Buscar en la biblioteca</label>' in html
    assert 'id="search-status"' in html and 'role="status"' in html
    assert 'id="command-error" class="command-error" aria-live="polite"' in html


def test_search_status_counts_results(client):
    html = client.get("/", params={"q": "Video"}).text
    status = html.split('id="search-status"', 1)[1].split("</span>", 1)[0]
    assert "resultado" in status


def test_command_bar_uses_inline_errors_not_native_bubbles(client):
    html = client.get("/").text
    form = html.split('<form class="command-form"', 1)[1].split(">", 1)[0]
    assert "novalidate" in form
    assert "replaceChildren" in html  # escribir limpia el error anterior


def test_empty_url_submit_returns_styled_error(client):
    response = client.post(
        "/trabajos", data={"url": ""}, headers={"HX-Request": "true", "Host": "localhost"}
    )
    assert response.status_code == 400
    assert "callout-error" in response.text and "Introduce la URL" in response.text


def test_post_labels_error_preserves_submitted_values(labeled):
    resp = labeled.post(
        "/c/demo/video-uno/etiquetas",
        data={"category": "", "new_category": "", "tags": "uno, dos"},
        headers={**LOCAL, "HX-Request": "true"},
    )
    assert resp.status_code == 400
    assert 'value="uno, dos"' in resp.text and 'data-original="python, ia"' in resp.text
    assert 'aria-invalid="true"' in resp.text and 'aria-describedby="lbl-error"' in resp.text
    assert 'id="lbl-error"' in resp.text and "autofocus" in resp.text
    form_tag = resp.text.split('id="labels-form"')[1].split(">")[0]
    assert "hidden" not in form_tag


def test_base_enables_swap_of_400_responses(labeled):
    assert 'name="htmx-config"' in labeled.get("/").text

# --------------------------------------------------------------------------- búsqueda


def _synth_client(tmp_path):
    root = tmp_path / "output"
    store = Store(root)
    cdir = store.channel_dir("UC1", "Cocina Río")
    texts = {
        "aaaaaaaaaaa": ("Pasta fresca", "20260101", "Una receta de masa casera con huevos."),
        "bbbbbbbbbbb": ("Otro vídeo", "20260301", "Hablamos de la PASTA " + "y más cosas " * 30),
        "ccccccccccc": ("Sin relación", "20260201", "Nada que ver. Café y música <b>x</b>."),
    }
    slugs = {}
    for vid, (title, date, idea) in texts.items():
        slug = _video(store, cdir, vid, title, date, tracks=[("es", "manual")])
        slugs[vid] = slug
        tdir = store.video_dir(cdir, slug) / store.summary_tracks(cdir, slug)[0][0]
        write_json(summary_json_path(tdir), Summary(idea, [Point("Punto", [1])]).to_dict())
    return TestClient(create_app(root)), store, slugs


def test_search_matches_synthesis_with_snippet(tmp_path):
    _, store, _ = _synth_client(tmp_path)
    hits = {r["video_id"]: r for r in library.search(store, "MÁSA")}
    assert set(hits) == {"aaaaaaaaaaa"}  # acento y mayúsculas ignorados
    hit = hits["aaaaaaaaaaa"]
    assert hit["match"] == ["síntesis"]
    s, e = hit["snippet_marks"][0]
    assert hit["snippet"][s:e].lower() == "masa"
    assert library.search(store, "zzzz") == []


def test_search_match_reasons_and_relevance_order(tmp_path):
    _, store, _ = _synth_client(tmp_path)
    hits = library.search(store, "pasta")
    # título antes que texto, aunque el de texto sea más reciente
    assert [r["video_id"] for r in hits] == ["aaaaaaaaaaa", "bbbbbbbbbbb"]
    assert hits[0]["match"] == ["título"] and hits[0]["rank"] == 0
    assert hits[1]["match"] == ["síntesis"] and hits[1]["rank"] == 3
    assert hits[1]["snippet"] and len(hits[1]["snippet"]) <= library.SNIPPET_CHARS + 2
    by_channel = library.search(store, "cocina rio")
    assert len(by_channel) == 3 and by_channel[0]["match"] == ["canal"]
    assert by_channel[0]["snippet"] is None and by_channel[0]["snippet_marks"] == []


def test_search_cache_invalidates_on_mtime(tmp_path):
    _, store, slugs = _synth_client(tmp_path)
    assert library.search(store, "dragon") == []
    cdir = store.channels()[0][0]
    slug = slugs["ccccccccccc"]
    path = summary_json_path(store.video_dir(cdir, slug) / store.summary_tracks(cdir, slug)[0][0])
    write_json(path, Summary("Un dragón", [Point("Punto", [1])]).to_dict())
    os.utime(path, (5000, 5000))
    assert [r["video_id"] for r in library.search(store, "dragon")] == ["ccccccccccc"]


def test_home_search_shows_total_reason_snippet_and_sorts(tmp_path):
    c, _, _ = _synth_client(tmp_path)
    html = c.get("/?q=pasta").text.split('id="results"')[1]
    assert "2 resultados" in html and "Coincide en: título" in html
    assert "Coincide en: síntesis" in html and "<mark>PASTA</mark>" in html
    assert html.index("Pasta fresca") < html.index("Otro vídeo")
    by_date = c.get("/?q=pasta&orden=fecha").text.split('id="results"')[1]
    assert by_date.index("Otro vídeo") < by_date.index("Pasta fresca")
    assert "&lt;b&gt;x&lt;/b&gt;" in c.get("/?q=musica").text


def _talky(store, cdir, vid, title, texts, *, cited=(), start_step=2000):
    slug = store.video_slug(cdir, vid, title)
    url = f"https://www.youtube.com/watch?v={vid}"
    meta = VideoMeta(vid, title, url, "UC1", "Demo", "20260102", 600, [Track("es", "auto", "u")])
    store.save_video_meta(cdir, slug, meta)
    tdir = store.track_dir(cdir, slug, Track("es", "auto", "u"))
    segs = [Segment(i + 1, i * start_step, t) for i, t in enumerate(texts)]
    write_json(transcript_path(tdir), Transcript(vid, title, url, "es", "auto", segs).to_dict())
    pts = [Point(f"Punto {n}", [sid]) for n, sid in enumerate(cited)]
    write_json(
        summary_json_path(tdir),
        Summary(central_idea="Idea", key_points=pts, examples=[], overview=pts[:1]).to_dict(),
    )
    write_atomic(store.visible_summary_path(cdir, slug), "# md")
    return slug


def test_transcript_blocks_group_segments_and_keep_anchors(client):
    store = Store(client.app.state.output)
    cdir = store.channel_dir("UC1", "Demo")
    texts = [f"palabra{i} " * 3 + ("fin." if i % 5 == 4 else "") for i in range(60)]
    slug = _talky(store, cdir, "dddddddddd1", "Hablado", texts, cited=(3, 4, 40))
    detail = library.video_detail(store, "demo", slug)
    blocks = detail["blocks"]
    assert 1 < len(blocks) < 60 / 3
    assert [s["id"] for b in blocks for s in b["segments"]] == list(range(1, 61))
    cited_blocks = [b for b in blocks if b["cited"]]
    assert {s["id"] for b in cited_blocks for s in b["segments"] if s["cited"]} == {3, 4, 40}
    link = detail["key_points"][0]["links"][0]
    assert link["cid"] == "cit-k0-0" and link["segment_id"] == 3
    assert link["cid"] in cited_blocks[0]["cites"].split()
    assert not detail["insufficient"]
    html = client.get(f"/c/demo/{slug}").text
    assert 'id="seg-3"' in html and 'id="seg-40"' in html
    assert 'id="cit-k0-0"' in html and 'data-cid="cit-k0-0"' in html and 'class="chip-src"' in html
    assert "Contenido verbal insuficiente" not in html
    assert 'id="transcript-cited-only"' in html and "Solo pasajes citados" in html
    assert 'id="transcript-prev"' in html and 'id="transcript-next"' in html


def test_insufficient_verbal_content():
    f = library.insufficient_verbal_content
    assert f([])
    assert f([Segment(1, 0, "hola mundo")])
    assert f([Segment(i, i, "[Música]") for i in range(1, 200)])
    assert f([Segment(i, i, "[Music]" if i % 2 else "♪ ♪") for i in range(1, 200)])
    assert not f([Segment(i, i, "una dos tres cuatro cinco") for i in range(1, 40)])


def test_insufficient_notice_and_reading_order(client):
    html = client.get("/c/demo/video-uno").text  # transcripción de pocas palabras
    assert 'id="insufficient-notice"' in html
    assert "Contenido verbal insuficiente para resumir" in html and 'href="#transcripcion"' in html
    assert (
        html.index('class="lead"')
        < html.index('id="sec-puntos"')
        < html.index('id="sec-desarrollo"')
        < html.index('id="sec-ejemplos"')
    )
    nav = html[html.index('class="read-nav"') :]
    assert nav.index("Puntos clave") < nav.index("Desarrollo") < nav.index("Ejemplos")
    assert nav.index("Ejemplos") < nav.index("Transcripción")
    assert 'class="meta-line"' in html


def test_legacy_banner_has_regenerate_and_unclassified_button(client):
    html = client.get("/c/demo/video-legacy").text
    banner = html[html.index("callout-actionable") :].split("</div>")[0]
    assert "data-regen-open" in banner
    assert 'action="/trabajos/reclasificar"' in html and "Clasificar</button>" in html
    assert 'name="video" value="video-legacy"' in html


def test_regen_dialog_shows_and_sends_track(client):
    html = client.get("/c/demo/video-dos?pista=en-auto").text
    dialog = html[html.index('id="regen-dialog"') :]
    assert 'name="subtitle_kind" value="auto"' in dialog and 'name="lang" value="en"' in dialog
    assert "Pista que se reutilizará" in dialog
    cfg = dialog[dialog.index("regen-config") :]
    assert "Configuración de ejecución" in cfg
    assert cfg.index("<summary") < cfg.index("/harness-selector")
    manual = client.get("/c/demo/video-dos?pista=es-manual").text
    assert 'name="subtitle_kind" value="manual"' in manual

def test_channel_row_actions_by_state(client, tmp_path):
    from algrano.storage import read_json

    cat = catalog_path(Store(tmp_path / "output").channel_dir("UC1", "Demo"))
    data = read_json(cat)
    data["videos"]["ggggggggggg"]["reason"] = (
        "No hay subtítulos compatibles (es, en) para este vídeo. Idiomas disponibles: fr, de."
    )
    write_json(cat, data)
    html = client.get("/c/demo").text
    assert 'name="url" value="https://www.youtube.com/watch?v=eeeeeeeeeee"' in html
    assert ">Reintentar</button>" in html
    assert ">Resumir</button>" in html
    assert "Resumir en francés" in html and 'name="lang" value="fr"' in html
    assert html.count("Ver en YouTube") == 3  # solo filas sin resumen


def test_channel_title_search(client):
    html = client.get("/c/demo?q=sin+SUBS").text
    table = html.split("<table")[1]
    assert "Sin subs" in table and "Video Uno" not in table
    assert "Ningún vídeo coincide" in client.get("/c/demo?q=zzz").text


def test_channel_batch_button_acts_on_filter(client):
    html = client.get("/c/demo?estado=failed").text
    assert "Reintentar este 1 fallido" in html
    assert 'name="video_ids" value="eeeeeeeeeee"' in html
    assert "Actualizar canal" in html
    assert "Se procesarán hasta 3 vídeos pendientes de 7" in html
    assert 'name="video_ids"' not in client.get("/c/demo").text


def test_channel_few_videos_puts_catalog_before_operations(tmp_path):
    root = tmp_path / "output"
    cdir = Store(root).channel_dir("UC2", "Chico")
    write_json(
        catalog_path(cdir),
        {
            "channel_url": "https://www.youtube.com/@chico",
            "videos": {"zzzzzzzzzzz": {"title": "Unico", "status": "pending"}},
        },
    )
    html = TestClient(create_app(root)).get("/c/chico").text
    assert html.index("<table") < html.index("Actualizar canal")
    assert 'class="ops"' in html


def test_available_langs_and_names():
    from algrano.web import library

    assert library.available_langs("x. Idiomas disponibles: en, es-419.") == [
        {"code": "en", "name": "inglés"},
        {"code": "es-419", "name": "español (419)"},
    ]
    assert library.available_langs(None) == []


def test_detect_states_and_invalid_url(client):
    ok = client.get("/nuevo/detectar", params={"url": "https://www.youtube.com/@nuevo"}).text
    assert "Procesar canal" in ok and "Se procesará todo el canal" in ok
    known = client.get("/nuevo/detectar", params={"url": CHANNEL_URL}).text
    assert "Actualizar canal" in known and "Se procesarán hasta 3 vídeos pendientes de 7" in known
    video = client.get("/nuevo/detectar", params={"url": "https://youtu.be/zzzzzzzzzzz"}).text
    assert "Resumir vídeo" in video
    done = client.get(
        "/nuevo/detectar", params={"url": "https://www.youtube.com/watch?v=aaaaaaaaaaa"}
    ).text
    assert "Abrir síntesis" in done and 'href="/c/demo/' in done
    bad = client.get("/nuevo/detectar", params={"url": "hola"}).text
    assert "data-invalid" in bad and "Ejemplo:" in bad and "disabled" in bad


def test_command_bar_groups_advanced_options(client):
    html = client.get("/").text
    assert "Configuración de ejecución" in html and "Alcance" in html
    assert "El resumen se escribe siempre en español" in html
    assert 'id="limit-error"' in html
