"""Trabajos de resumen: formulario, cola, detalle con log en vivo (SSE) y selector de harness."""

from __future__ import annotations

import asyncio
from html import escape
from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse, StreamingResponse

from algrano.cli import resolve_settings
from algrano.harnesses import HARNESSES
from algrano.models import AlgranoError
from algrano.storage import Store
from algrano.urls import classify_url
from algrano.web.jobs import Job, available_langs, channel_link, fallback_title, summary_link
from algrano.web.lookup import channel_name, find_channel_info, find_video_info, video_title

router = APIRouter()


def _render(request: Request, name: str, status_code: int = 200, **ctx: Any) -> HTMLResponse:
    return request.app.state.templates.TemplateResponse(request, name, ctx, status_code=status_code)


async def _form(request: Request) -> dict[str, str]:
    """Cuerpo application/x-www-form-urlencoded (sin depender de python-multipart)."""
    data = parse_qs((await request.body()).decode("utf-8", "replace"), keep_blank_values=True)
    return {k: v[-1] for k, v in data.items()}


def _job_title(request: Request, job: Job) -> str:
    return _titles(request, [job])[job.id]


def _job_ctx(request: Request, job: Job) -> dict[str, Any]:
    output = request.app.state.output
    error = str(job.result.get("error") or "")
    return {
        "job": job,
        "title": _job_title(request, job),
        "alt_langs": available_langs(error)
        if job.result.get("video_status") == "no_subtitles"
        else [],
        "retry_fields": _retry_fields(job),
        "switch_href": "/nuevo?" + _switch_qs(job),
        "summary_href": summary_link(output, job.result.get("summary_path")),
        "channel_href": channel_link(output, job.result.get("index_path")),
        "harness_label": HARNESSES[job.harness].label if job.harness in HARNESSES else job.harness,
    }


def _retry_fields(job: Job) -> list[tuple[str, str]]:
    """Campos ocultos que reproducen el trabajo en POST /trabajos (o /trabajos/reclasificar)."""
    p = job.params
    if job.kind == "relabel":
        keys = {"canal": p.get("canal"), "video": p.get("video")}
        for flag in ("only_pending", "force"):
            keys[flag] = "1" if p.get(flag) else "0"
    else:
        keys = {
            "url": p.get("url"),
            "lang": p.get("lang"),
            "refresh_summary": "1" if p.get("refresh_summary") else "0",
            "refresh_labels": "1" if p.get("refresh_labels") else "0",
            "limit": p.get("limit"),
            "harness": p.get("harness"),
            "model": p.get("model"),
            "reasoning_effort": p.get("reasoning_effort"),
            "timeout": p.get("timeout"),
            # Lista separada por comas, tal como la acepta create_job.
            "video_ids": ",".join(p["video_ids"]) if p.get("video_ids") else None,
        }
    return [(k, str(v)) for k, v in keys.items() if v not in (None, "")]


def _switch_qs(job: Job) -> str:
    """Formulario de nuevo trabajo con los mismos parámetros, sin fijar el motor."""
    from urllib.parse import urlencode

    skip = ("harness", "model", "reasoning_effort", "refresh_summary", "refresh_labels")
    return urlencode([(k, v) for k, v in _retry_fields(job) if k not in skip])


def _selector_ctx(request: Request, values: dict[str, str]) -> dict[str, Any]:
    config_path = request.app.state.config_path
    error = None
    try:
        default = resolve_settings(config_path).harness
    except AlgranoError as e:
        default, error = next(iter(HARNESSES)), str(e)
    name = values.get("harness") or default
    if name not in HARNESSES:
        name = default
    harness = HARNESSES[name]
    try:
        active = resolve_settings(config_path, harness=name).active()
    except AlgranoError as e:
        active, error = None, error or str(e)
    effort = values.get("reasoning_effort") or ""
    return {
        "harnesses": HARNESSES,
        "selected": name,
        "harness": harness,
        "model": values.get("model", ""),
        "model_placeholder": (active.model if active and active.model else None)
        or f"por defecto de {harness.label}",
        "effort": effort if effort in harness.efforts else "",
        "efforts": harness.efforts,
        "effort_default": (active.reasoning_effort if active else None),
        "timeout": values.get("timeout", ""),
        "timeout_placeholder": f"{active.timeout:g}" if active else "600",
        "config_error": error,
    }


@router.get("/harness-selector", response_class=HTMLResponse)
def harness_selector(request: Request) -> HTMLResponse:
    values = dict(request.query_params)
    return _render(request, "partials/harness_selector.html", **_selector_ctx(request, values))


# ------------------------------------------------------------------ formulario


def _form_page(request: Request, values: dict[str, str], error: str | None, status: int = 200):
    return _render(
        request,
        "new.html",
        status_code=status,
        active="new",
        form=values,
        values=values,
        error=error,
        selector_qs=_selector_qs(values),
    )


def _selector_qs(values: dict[str, str]) -> str:
    from urllib.parse import urlencode

    keys = ("harness", "model", "reasoning_effort", "timeout")
    return urlencode({k: values[k] for k in keys if values.get(k)})


@router.get("/nuevo", response_class=HTMLResponse)
def new_job(request: Request) -> HTMLResponse:
    values = {k: v for k, v in request.query_params.items()}
    return _form_page(request, values, None)


@router.get("/nuevo/detectar", response_class=HTMLResponse)
def detect(request: Request, url: str = "", limit: str = "") -> HTMLResponse:
    kind, error, known = None, None, None
    if url.strip():
        try:
            kind = classify_url(url.strip())
        except AlgranoError as e:
            error = str(e)
        else:
            store = Store(request.app.state.output)
            known = (find_video_info if kind == "video" else find_channel_info)(store, url.strip())
    return _render(
        request,
        "partials/detect.html",
        kind=kind,
        error=error,
        known=known,
        has_url=bool(url.strip()),
        limit=limit.strip(),
    )


@router.post("/trabajos")
async def create_job(request: Request):
    values = await _form(request)
    params = {
        "url": values.get("url", ""),
        "lang": values.get("lang"),
        "subtitle_kind": values.get("subtitle_kind"),
        "refresh_summary": values.get("refresh_summary", "") not in ("", "0", "false"),
        "refresh_labels": values.get("refresh_labels", "") not in ("", "0", "false"),
        "limit": values.get("limit"),
        "video_ids": values.get("video_ids"),
        "harness": values.get("harness"),
        "model": values.get("model"),
        "reasoning_effort": values.get("reasoning_effort"),
        "timeout": values.get("timeout"),
    }
    try:
        job = request.app.state.jobs.submit(params)
    except AlgranoError as e:
        if request.headers.get("hx-request"):
            if "límite" in str(e):
                # Error del campo «límite»: se muestra junto al campo (dentro de las opciones).
                return HTMLResponse(
                    escape(str(e)),
                    status_code=400,
                    headers={"HX-Retarget": "#limit-error", "HX-Reswap": "innerHTML"},
                )
            return _render(request, "partials/command_error.html", status_code=400, error=str(e))
        return _form_page(request, values, str(e), 400)
    if request.headers.get("hx-request"):
        return HTMLResponse("", headers={"HX-Redirect": f"/trabajos/{job.id}"})
    return RedirectResponse(f"/trabajos/{job.id}", status_code=303)


@router.post("/trabajos/reclasificar")
async def create_relabel_job(request: Request):
    """Encola una reclasificación: biblioteca, canal (`canal`) o vídeo (`canal` + `video`)."""
    values = await _form(request)
    flag = ("", "0", "false")
    params = {
        "canal": values.get("canal"),
        "video": values.get("video"),
        "only_pending": values.get("only_pending", "") not in flag,
        "force": values.get("force", "") not in flag,
    }
    try:
        job = request.app.state.jobs.submit_relabel(params)
    except AlgranoError as e:
        return HTMLResponse(escape(str(e)), status_code=400)
    return RedirectResponse(f"/trabajos/{job.id}", status_code=303)


# ------------------------------------------------------------------ lista y detalle


def _titles(request: Request, jobs: list[Job]) -> dict[str, str]:
    """Título legible por trabajo (vídeo o canal de la biblioteca); se cachea al conocerlo."""
    store = Store(request.app.state.output)
    titles: dict[str, str] = {}
    for job in jobs:
        title = job.result.get("title")
        if not title and job.kind in ("video", "channel"):
            url = str(job.params.get("url") or "")
            title = (video_title if job.kind == "video" else channel_name)(store, url)
            if title and not job.is_active:
                job.result["title"] = title
        titles[job.id] = title or fallback_title(job.kind, job.params)
    return titles


@router.get("/trabajos", response_class=HTMLResponse)
def list_jobs(request: Request) -> HTMLResponse:
    jobs = request.app.state.jobs.list()
    return _render(request, "jobs.html", active="jobs", jobs=jobs, titles=_titles(request, jobs))


@router.get("/trabajos/tabla", response_class=HTMLResponse)
def jobs_table(request: Request) -> HTMLResponse:
    jobs = request.app.state.jobs.list()
    return _render(request, "partials/jobs_table.html", jobs=jobs, titles=_titles(request, jobs))


@router.get("/trabajos/activos", response_class=HTMLResponse)
def active_jobs(request: Request) -> HTMLResponse:
    jobs = request.app.state.jobs.list()
    running = sum(1 for job in jobs if job.status == "running")
    queued = sum(1 for job in jobs if job.status == "queued")
    n = running + queued
    if not n:
        return HTMLResponse("")
    parts = ([f"{running} en curso"] if running else []) + ([f"{queued} en cola"] if queued else [])
    label = " · ".join(parts)
    return HTMLResponse(
        f'<span class="activity-dot" aria-hidden="true"></span>'
        f'<span class="act-long" aria-hidden="true">{label}</span>'
        f'<span class="act-short" aria-hidden="true">{n}</span>'
        f'<span class="sr-only">{label}</span>'
    )


def _get_or_404(request: Request, job_id: str) -> Job | None:
    return request.app.state.jobs.get(job_id)


@router.get("/trabajos/{job_id}", response_class=HTMLResponse)
def job_detail(request: Request, job_id: str) -> HTMLResponse:
    job = _get_or_404(request, job_id)
    if job is None:
        return _render(request, "job.html", status_code=404, active="jobs", job=None)
    return _render(request, "job.html", active="jobs", **_job_ctx(request, job))


@router.post("/trabajos/{job_id}/cancelar")
def cancel_job(request: Request, job_id: str):
    request.app.state.jobs.cancel(job_id)
    return RedirectResponse(f"/trabajos/{job_id}", status_code=303)


def _sse(event: str, data: str) -> str:
    body = "\n".join(f"data: {line}" for line in data.split("\n"))
    return f"event: {event}\n{body}\n\n"


@router.get("/trabajos/{job_id}/stream")
async def job_stream(request: Request, job_id: str):
    manager = request.app.state.jobs
    job = manager.get(job_id)
    if job is None:
        return HTMLResponse("Trabajo no encontrado.", status_code=404)

    async def events():
        sent = 0
        last_progress: tuple[dict[str, int], str | None] | None = None
        last_state: tuple[str, bool] | None = None
        progress_tpl = request.app.state.templates.get_template("partials/job_progress.html")
        while True:
            snap = manager.snapshot(job_id, sent)
            if snap is None:
                return
            lines, finished, progress = snap
            for line in lines:
                clean = line.replace("\r", "").replace("\n", " ")
                yield _sse("log", f'<span class="log-line">{escape(clean)}</span>')
            sent += len(lines)
            marker = (progress, job.current_video)
            if job.kind == "channel" and marker != last_progress and progress["total"]:
                last_progress = marker
                yield _sse("progress", progress_tpl.render(job=job, progress=progress).strip())
            state = (job.status, job.cancel_requested)
            if not finished and state != last_state:
                # En cola → en curso o "cancelación solicitada": se vuelve a pintar el estado.
                last_state = state
                last_progress = None  # el bloque de estado incluye el progreso: se repite
                ctx = _job_ctx(request, job)
                html = request.app.state.templates.get_template("partials/job_state.html").render(
                    request=request, **ctx
                )
                yield _sse("status", html.replace("\r", ""))
            if finished:
                ctx = _job_ctx(request, job)
                env = request.app.state.templates
                html = env.get_template("partials/job_state.html").render(request=request, **ctx)
                # Los metadatos (hora de fin) se sustituyen fuera de banda.
                html += env.get_template("partials/job_meta.html").render(oob=True, **ctx)
                yield _sse("done", html.replace("\r", ""))
                return
            if await request.is_disconnected():
                return
            await asyncio.sleep(0.2)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
