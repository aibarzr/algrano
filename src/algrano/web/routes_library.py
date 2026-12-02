"""Biblioteca de resúmenes: canales, vídeos y búsqueda."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from algrano.storage import Store
from algrano.web import library

router = APIRouter()


def _store(request: Request) -> Store:
    return Store(request.app.state.output)


def _render(request: Request, name: str, context: dict):
    return request.app.state.templates.TemplateResponse(
        request, name, {"active": "library", "statuses": library.STATUS_LABELS, **context}
    )


@router.get("/")
def library_home(request: Request, q: str = ""):
    store = _store(request)
    ctx = {
        "channels": library.list_channels(store),
        "recent": library.recent_summaries(store, 8),
        "q": q,
        "results": library.search(store, q) if q.strip() else [],
    }
    return _render(request, "library.html", ctx)


@router.get("/c/{canal}")
def channel_page(request: Request, canal: str, estado: str = ""):
    data = library.channel_videos(_store(request), canal)
    if data is None:
        raise HTTPException(404, "Canal no encontrado")
    videos = data["videos"]
    if estado in library.STATUSES:
        videos = [v for v in videos if v["status"] == estado]
    else:
        estado = ""
    return _render(request, "channel.html", {"channel": data, "videos": videos, "estado": estado})


@router.get("/c/{canal}/{video}")
def video_page(request: Request, canal: str, video: str, pista: str | None = None):
    data = library.video_detail(_store(request), canal, video, pista)
    if data is None:
        raise HTTPException(404, "Vídeo no encontrado")
    return _render(request, "video.html", {"v": data})
