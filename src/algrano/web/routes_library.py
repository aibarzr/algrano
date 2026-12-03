"""Biblioteca de resúmenes: canales, vídeos, búsqueda y etiquetas."""

from __future__ import annotations

from urllib.parse import parse_qs, urlencode

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

from algrano import labels as labels_mod
from algrano.config import LabelSettings
from algrano.models import ConfigError
from algrano.storage import Store
from algrano.web import library

router = APIRouter()

TAG_PANEL_LIMIT = 30


def _store(request: Request) -> Store:
    return Store(request.app.state.output)


def _render(request: Request, name: str, context: dict, status_code: int = 200):
    return request.app.state.templates.TemplateResponse(
        request,
        name,
        {"active": "library", "statuses": library.STATUS_LABELS, **context},
        status_code=status_code,
    )


def _label_settings(request: Request) -> LabelSettings:
    from algrano.cli import resolve_settings

    try:
        return resolve_settings(request.app.state.config_path).labels
    except ConfigError:
        return LabelSettings()


def _orden(raw: str) -> str:
    return raw if raw in library.ORDERS else ""


def _page_number(raw: str) -> int:
    try:
        return int(raw)
    except ValueError:
        return 1


def _url_with(request: Request, anchor: str = "", **changes: str) -> str:
    """URL de la petición actual cambiando parámetros (vacío = quitar); conserva el resto."""
    params = [(k, v) for k, v in request.query_params.multi_items() if k not in changes]
    params += [(k, v) for k, v in changes.items() if v]
    return request.url.path + (f"?{urlencode(params)}" if params else "") + anchor


def _sort_ctx(request: Request, orden: str, anchor: str = "") -> dict:
    """Enlaces de cabecera para ordenar por fecha o título (conservan filtros y quitan pagina)."""
    newest = orden in ("", "fecha")
    return {
        "orden": orden,
        "fecha_url": _url_with(request, anchor, orden="-fecha" if newest else "fecha", pagina=""),
        "titulo_url": _url_with(request, anchor, orden="titulo", pagina=""),
    }


def _paged(
    request: Request, rows: list[dict], pagina: str, anchor: str = ""
) -> tuple[list[dict], dict]:
    """Página de `rows` y datos del paginador (enlaces conservan el resto de parámetros)."""
    total = len(rows)
    shown, page, pages = library.paginate(rows, _page_number(pagina))
    first = (page - 1) * library.PAGE_SIZE + 1 if total else 0
    pager = {
        "page": page,
        "pages": pages,
        "first": first,
        "last": first + len(shown) - 1 if total else 0,
        "total": total,
        "prev_url": _url_with(request, anchor, pagina=str(page - 1) if page > 2 else "")
        if page > 1
        else None,
        "next_url": _url_with(request, anchor, pagina=str(page + 1)) if page < pages else None,
    }
    return shown, pager


def _explorer_url(
    q: str = "", categoria: str = "", tag: str = "", orden: str = "", pagina: str = ""
) -> str:
    """URL del explorador con el estado dado (los vacíos se omiten)."""
    pairs = (("q", q), ("categoria", categoria), ("tag", tag), ("orden", orden), ("pagina", pagina))
    params = [(k, v) for k, v in pairs if v]
    return "/" + (f"?{urlencode(params)}" if params else "")


def _filters_ctx(store: Store, q: str, categoria: str, tag: str, orden: str) -> dict:
    """Catálogo y filtros activos; todos los enlaces se construyen desde el estado actual."""
    q = q.strip()
    slug = library.category_slug(categoria) if categoria.strip() else ""
    tag = tag.strip().lstrip("#")
    name = library.category_name(store, categoria) if slug else None
    all_tags = library.list_tags(store)
    known_tags = {library._tag_key(t["tag"]) for t in all_tags}

    def url(**changes: str) -> str:
        state = {"q": q, "categoria": slug, "tag": tag, "orden": orden, **changes}
        return _explorer_url(**state)

    return {
        "categories": [
            {**c, "url": url(categoria=c["slug"])} for c in library.list_categories(store)
        ],
        "tags": [{**t, "url": url(tag=t["tag"])} for t in all_tags[:TAG_PANEL_LIMIT]],
        "tag_total": len(all_tags),
        "categoria": slug,
        "categoria_name": name,
        "tag": tag,
        "unknown_categoria": bool(slug) and name is None,
        "unknown_tag": bool(tag) and library._tag_key(tag) not in known_tags,
        "urls": {
            "no_categoria": url(categoria=""),
            "no_tag": url(tag=""),
            "no_q": url(q=""),
            "no_filters": url(categoria="", tag=""),
            "clear_all": _explorer_url(orden=""),
        },
    }


@router.get("/")
def library_home(
    request: Request,
    q: str = "",
    categoria: str = "",
    tag: str = "",
    orden: str = "",
    pagina: str = "1",
):
    store = _store(request)
    orden = _orden(orden)
    q = q.strip()
    filtered = bool(categoria.strip() or tag.strip())
    if filtered:
        results = library.videos_by(store, categoria, tag)
        if q:
            results = library.search_rows(store, results, q)
    else:
        results = library.search(store, q, limit=10**6) if q else []
    # Con búsqueda y sin orden explícito, por relevancia; sin búsqueda, "relevancia" no aplica.
    if orden == "relevancia" and not q:
        orden = ""
    effective = orden or ("relevancia" if q else "")
    results, pager = _paged(request, library.sort_rows(results, effective), pagina)
    active = bool(q or filtered)
    ctx = {
        "pager": pager,
        "orden": orden,
        "effective_orden": effective or "fecha",
        "sort": _sort_ctx(request, effective),
        "channels": [] if active else library.list_channels(store),
        "recent": [] if active else library.recent_summaries(store, 8),
        "q": q,
        "filtered": filtered,
        "active": active,
        "results": results,
        "show_status": any(r["status"] != "summarized" for r in results),
        **_filters_ctx(store, q, categoria, tag, orden),
    }
    return _render(request, "library.html", ctx)


def _redirect_to_explorer(request: Request, **filters: str):
    keep = {k: request.query_params.get(k, "") for k in ("q", "orden", "pagina")}
    return RedirectResponse(_explorer_url(**keep, **filters), status_code=307)


@router.get("/categoria/{slug}")
def category_page(request: Request, slug: str):
    return _redirect_to_explorer(request, categoria=slug)


@router.get("/t/{tag}")
def tag_page(request: Request, tag: str):
    return _redirect_to_explorer(request, tag=tag)


@router.get("/c/{canal}")
def channel_page(
    request: Request,
    canal: str,
    estado: str = "",
    orden: str = "",
    pagina: str = "1",
    q: str = "",
):
    store = _store(request)
    data = library.channel_videos(store, canal)
    if data is None:
        raise HTTPException(404, "Canal no encontrado")
    videos = data["videos"]
    if estado in library.STATUSES:
        videos = [v for v in videos if v["status"] == estado]
    else:
        estado = ""
    # Lote del filtro de estado: todos los vídeos mostrados por estado (no solo la página).
    batch_ids = [v["video_id"] for v in videos] if estado and estado != "summarized" else []
    q = q.strip()
    if q:
        needle = library._norm(q)
        videos = [v for v in videos if needle in library._norm(v["title"])]
    orden = _orden(orden)
    videos = library.sort_rows(videos, orden, summarized_first=True)
    videos, pager = _paged(request, videos, pagina)
    profile = library.channel_profile(store, canal)
    return _render(
        request,
        "channel.html",
        {
            "channel": data,
            "sort": _sort_ctx(request, orden),
            "pager": pager,
            "videos": videos,
            "estado": estado,
            "q": q,
            "batch_ids": ",".join(batch_ids),
            "batch_count": len(batch_ids),
            "to_process": data["total"] - data["counts"]["summarized"],
            "pivot_videos": library.pivot_videos(store, canal, data["videos"]),
            "profile": profile,
            "dominant_slug": library.category_slug(profile.dominant)
            if profile and profile.dominant
            else None,
            "pivot_slug": library.category_slug(profile.pivot["category"])
            if profile and profile.pivot
            else None,
        },
    )


@router.get("/c/{canal}/{video}")
def video_page(request: Request, canal: str, video: str, pista: str | None = None):
    store = _store(request)
    data = library.video_detail(store, canal, video, pista)
    if data is None:
        raise HTTPException(404, "Vídeo no encontrado")
    return _render(
        request,
        "video.html",
        {"v": data, "all_categories": [c["name"] for c in library.list_categories(store)]},
    )


def _split_tags(raw: str) -> list[str]:
    return [t.strip().lstrip("#") for t in raw.split(",") if t.strip().lstrip("#")]


@router.post("/c/{canal}/{video}/etiquetas")
async def edit_labels(request: Request, canal: str, video: str):
    raw = parse_qs((await request.body()).decode("utf-8", "replace"), keep_blank_values=True)
    form = {k: v[-1] for k, v in raw.items()}
    category, new_category, tags = (
        form.get("category", ""),
        form.get("new_category", ""),
        form.get("tags", ""),
    )
    store = _store(request)
    data = library.video_detail(store, canal, video)
    if data is None:
        raise HTTPException(404, "Vídeo no encontrado")
    channel_dir = library._find_channel(store, canal)[0]  # type: ignore[index]
    chosen = new_category.strip() or category.strip()
    error = None
    try:
        labels_mod.set_manual_labels(
            store, _label_settings(request), channel_dir, video, chosen, _split_tags(tags)
        )
    except ValueError as exc:
        error = str(exc)
    htmx = request.headers.get("hx-request") == "true"
    if error is None and not htmx:
        return RedirectResponse(f"/c/{canal}/{video}", status_code=303)
    data = library.video_detail(store, canal, video)
    ctx = {
        "v": data,
        "all_categories": [c["name"] for c in library.list_categories(store)],
        "error": error,
        "editing": error is not None,
        "submitted": {"category": chosen, "tags": tags} if error else None,
    }
    if not htmx:
        return _render(request, "video.html", ctx, status_code=400)
    resp = _render(request, "partials/labels_block.html", ctx, status_code=400 if error else 200)
    return resp
