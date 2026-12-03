"""Aplicación web local (FastAPI)."""

from __future__ import annotations

import re
import threading
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exception_handlers import http_exception_handler
from fastapi.responses import PlainTextResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.exceptions import HTTPException as StarletteHTTPException

from algrano.web.library import lang_name
from algrano.web.timefmt import fecha, relative_time

WEB_DIR = Path(__file__).parent
_HOST_RE = re.compile(r"^(localhost|127\.0\.0\.1)(:\d+)?$")
_ORIGIN_RE = re.compile(r"^http://(localhost|127\.0\.0\.1)(:\d+)?$")
_SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def create_app(output: Path, config_path: Path | None = None) -> FastAPI:
    from algrano.web import routes_jobs, routes_library, routes_settings
    from algrano.web.jobs import JobManager

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        yield
        app.state.jobs.shutdown()

    app = FastAPI(
        title="AlGrano", docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan
    )
    app.state.output = Path(output)
    app.state.config_path = config_path
    app.state.jobs = JobManager(app.state.output, config_path)
    app.state.templates = Jinja2Templates(
        directory=WEB_DIR / "templates"
    )  # autoescape activo para .html
    app.state.templates.env.filters["hace"] = relative_time
    app.state.templates.env.filters["fecha"] = fecha
    app.state.templates.env.filters["idioma"] = lang_name
    app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        # Defensa contra CSRF y DNS rebinding: solo peticiones desde localhost.
        if request.method not in _SAFE_METHODS:
            host = request.headers.get("host", "")
            origin = request.headers.get("origin")
            if not _HOST_RE.match(host) or (origin is not None and not _ORIGIN_RE.match(origin)):
                return PlainTextResponse("Petición no permitida.", status_code=403)
        return await call_next(request)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException):
        if exc.status_code != 404:
            return await http_exception_handler(request, exc)
        message = str(exc.detail) if exc.detail != "Not Found" else "Página no encontrada"
        return app.state.templates.TemplateResponse(
            request, "error.html", {"message": message}, status_code=404
        )

    app.include_router(routes_library.router)
    app.include_router(routes_jobs.router)
    app.include_router(routes_settings.router)
    return app


def serve(output: Path, config_path: Path | None, port: int, open_browser: bool) -> None:
    import uvicorn

    app = create_app(output, config_path)
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    url = f"http://127.0.0.1:{port}/"
    if open_browser:

        def _open() -> None:
            while not server.started and not server.should_exit:
                threading.Event().wait(0.1)
            if server.started:
                webbrowser.open(url)

        threading.Thread(target=_open, daemon=True).start()
    print(f"algrano: interfaz en {url} (Ctrl+C para salir)")
    server.run()
