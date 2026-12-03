"""Cola de trabajos en segundo plano (un único hilo trabajador, FIFO)."""

from __future__ import annotations

import queue
import re
import threading
import uuid
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from algrano import channel, harnesses, pipeline, relabel
from algrano.cli import resolve_settings
from algrano.harnesses import get_harness
from algrano.models import AlgranoError, ConfigError, ProviderUnavailableError
from algrano.storage import Store
from algrano.urls import classify_url, parse_channel_url, parse_video_url
from algrano.youtube import YouTube

ACTIVE = ("queued", "running")
STATUS_LABELS = {
    "queued": "En cola",
    "running": "En curso",
    "done": "Completado",
    "failed": "Fallido",
    "cancelled": "Cancelado",
    "stopped_by_provider": "Detenido por proveedor",
}


_POSITION_RE = re.compile(r"^\[(\d+)/(\d+)\] ")


def update_progress(progress: dict[str, int], line: str) -> bool:
    """Actualiza `progress` {done,total,failed} a partir de una línea de log del canal.

    `[n/total] título` marca que se empieza el vídeo n (hechos: n-1); `Error: ...` es un
    vídeo fallido. Devuelve True si algo cambió."""
    before = dict(progress)
    match = _POSITION_RE.match(line)
    if match:
        position, total = int(match.group(1)), int(match.group(2))
        if total > 0 and 1 <= position <= total:
            progress["total"] = total
            progress["done"] = position - 1
    elif line.startswith("Error: "):
        progress["failed"] += 1
    return progress != before


KINDS = ("manual", "auto")

def current_title(line: str) -> str | None:
    """Título del vídeo en curso a partir de una línea `[n/total] título`."""
    match = _POSITION_RE.match(line)
    return line[match.end() :].strip() or None if match else None


_AVAILABLE_RE = re.compile(r"Idiomas disponibles: ([^.]+)\.")


def available_langs(error: str | None) -> list[str]:
    """Idiomas alternativos citados en el error "No hay subtítulos compatibles (...)"."""
    match = _AVAILABLE_RE.search(error or "")
    if not match:
        return []
    return [lang.strip() for lang in match.group(1).split(",") if lang.strip()]


def fallback_title(kind: str, params: dict[str, Any]) -> str:
    """Nombre legible cuando el vídeo o canal aún no está en la biblioteca."""
    url = str(params.get("url") or "")
    if kind == "relabel":
        scope = params.get("scope")
        if scope == "library":
            return "Reclasificar la biblioteca"
        return f"Reclasificar {params.get('video') or params.get('canal') or url}"
    if kind == "video":
        try:
            return f"Vídeo de YouTube ({parse_video_url(url).video_id})"
        except AlgranoError:
            return "Vídeo de YouTube"
    try:
        ref = parse_channel_url(url)
        return f"Canal de YouTube (@{ref.handle})" if ref.handle else "Canal de YouTube"
    except AlgranoError:
        return "Canal de YouTube"


def _now() -> datetime:
    return datetime.now().astimezone()


@dataclass
class Job:
    id: str
    kind: str  # "video" | "channel" | "relabel"
    params: dict[str, Any]
    status: str = "queued"
    created: datetime = field(default_factory=_now)
    started: datetime | None = None
    finished: datetime | None = None
    lines: list[str] = field(default_factory=list)
    result: dict[str, Any] = field(default_factory=dict)
    harness: str = ""
    model: str | None = None
    reasoning_effort: str | None = None
    cancel_requested: bool = False
    progress: dict[str, int] = field(default_factory=lambda: {"done": 0, "total": 0, "failed": 0})
    settings: Any = None
    current_video: str | None = None

    @property
    def is_active(self) -> bool:
        return self.status in ACTIVE

    @property
    def status_label(self) -> str:
        if self.cancel_requested and self.is_active:
            return "Cancelando"
        return STATUS_LABELS.get(self.status, self.status)


def _clean(value: Any) -> Any:
    if isinstance(value, str):
        value = value.strip()
        return value or None
    return value


def summary_link(output: Path, summary_path: str | None) -> str | None:
    """Ruta del Markdown dentro de `output` -> /c/{canal}/{vídeo}."""
    if not summary_path:
        return None
    try:
        rel = Path(summary_path).resolve().relative_to(Path(output).resolve())
    except (ValueError, OSError):
        return None
    if len(rel.parts) != 2:
        return None
    return f"/c/{rel.parts[0]}/{rel.stem}"


def channel_link(output: Path, index_path: str | None) -> str | None:
    if not index_path:
        return None
    try:
        rel = Path(index_path).resolve().relative_to(Path(output).resolve())
    except (ValueError, OSError):
        return None
    return f"/c/{rel.parts[0]}" if len(rel.parts) == 2 else None


class JobManager:
    def __init__(
        self,
        output: Path,
        config_path: Path | None,
        process_video: Callable[..., Any] = pipeline.process_video,
        process_channel: Callable[..., Any] = channel.process_channel,
        make_llm: Callable[[Any], Any] = harnesses.make_llm,
        youtube_factory: Callable[[], Any] = YouTube,
        relabel_fn: Callable[..., Any] = relabel.relabel,
    ) -> None:
        self.output = Path(output)
        self.config_path = config_path
        self._process_video = process_video
        self._process_channel = process_channel
        self._make_llm = make_llm
        self._youtube_factory = youtube_factory
        self._relabel = relabel_fn
        self._jobs: dict[str, Job] = {}
        self._queue: queue.Queue[str | None] = queue.Queue()
        self._lock = threading.RLock()
        self._thread: threading.Thread | None = None

    # ------------------------------------------------------------------ API

    def submit(self, params: dict[str, Any]) -> Job:
        p = {k: _clean(v) for k, v in params.items()}
        url = p.get("url")
        if not url:
            raise ConfigError("Introduce la URL de un vídeo o de un canal de YouTube.")
        kind = classify_url(url)
        limit = p.get("limit")
        if limit is not None:
            try:
                limit = int(limit)
            except (TypeError, ValueError):
                raise ConfigError("El límite debe ser un entero mayor o igual que 1.") from None
            if limit < 1:
                raise ConfigError("El límite debe ser un entero mayor o igual que 1.")
        video_ids = p.get("video_ids")
        if isinstance(video_ids, str):
            video_ids = [v.strip() for v in video_ids.split(",") if v.strip()]
        video_ids = list(video_ids) if video_ids and kind == "channel" else None
        timeout = p.get("timeout")
        if timeout is not None:
            try:
                timeout = float(timeout)
            except (TypeError, ValueError):
                raise ConfigError("El timeout debe ser un número mayor que 0.") from None
            if not timeout > 0:
                raise ConfigError("El timeout debe ser un número mayor que 0.")
        settings = resolve_settings(
            self.config_path, p.get("harness"), p.get("model"), p.get("reasoning_effort"), timeout
        )
        stored = {
            "url": url,
            "lang": p.get("lang"),
            "subtitle_kind": p["subtitle_kind"] if p.get("subtitle_kind") in KINDS else None,
            "refresh_summary": bool(p.get("refresh_summary")),
            "refresh_labels": bool(p.get("refresh_labels")),
            "limit": limit if kind == "channel" else None,
            "video_ids": video_ids,
            "harness": p.get("harness"),
            "model": p.get("model"),
            "reasoning_effort": p.get("reasoning_effort"),
            "timeout": timeout,
        }
        return self._enqueue(kind, stored, settings)

    def submit_relabel(self, params: dict[str, Any]) -> Job:
        """Reclasificación de la biblioteca, un canal (`canal`) o un vídeo (`canal` + `video`)."""
        p = {k: _clean(v) for k, v in params.items()}
        canal, video = p.get("canal"), p.get("video")
        if video and not canal:
            raise ConfigError("Para reclasificar un vídeo hay que indicar su canal.")
        if video:
            scope, target = "video", f"{canal}/{video}"
        elif canal:
            scope, target = "channel", canal
        else:
            scope, target = "library", "Biblioteca completa"
        settings = resolve_settings(self.config_path)
        stored = {
            "url": target,
            "scope": scope,
            "canal": canal,
            "video": video,
            "only_pending": bool(p.get("only_pending")),
            "force": bool(p.get("force")),
            "lang": None,
            "refresh_summary": False,
            "limit": None,
        }
        return self._enqueue("relabel", stored, settings)

    def _enqueue(self, kind: str, stored: dict[str, Any], settings: Any) -> Job:
        active = settings.active()
        label = get_harness(active.harness).label
        job = Job(
            id=uuid.uuid4().hex[:8],
            kind=kind,
            params=stored,
            harness=active.harness,
            model=active.model,
            reasoning_effort=active.reasoning_effort,
            settings=settings,
        )
        job.lines.extend(settings.warnings)
        job.lines.append(
            f"Harness: {label}"
            f" · Modelo: {active.model or f'por defecto de {label}'}"
            f" · Razonamiento: {active.reasoning_effort or f'por defecto de {label}'}"
        )
        with self._lock:
            self._jobs[job.id] = job
            self._ensure_worker()
        self._queue.put(job.id)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def list(self) -> list[Job]:
        with self._lock:
            return sorted(self._jobs.values(), key=lambda j: j.created, reverse=True)

    def cancel(self, job_id: str) -> Job | None:
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            if job.status == "queued":
                job.status = "cancelled"
                job.finished = _now()
                job.lines.append("Cancelado antes de empezar.")
            elif job.status == "running":
                job.cancel_requested = True
            return job

    def snapshot(self, job_id: str, start: int) -> tuple[list[str], bool, dict[str, int]] | None:
        """Líneas desde `start`, si el trabajo ya terminó y su progreso, de forma consistente."""
        with self._lock:
            job = self._jobs.get(job_id)
            if job is None:
                return None
            return list(job.lines[start:]), not job.is_active, dict(job.progress)

    def shutdown(self) -> None:
        with self._lock:
            for job in self._jobs.values():
                if job.is_active:
                    job.cancel_requested = True
        self._queue.put(None)

    # ------------------------------------------------------------------ worker

    def _ensure_worker(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._worker, name="algrano-jobs", daemon=True)
            self._thread.start()

    def _worker(self) -> None:
        while True:
            job_id = self._queue.get()
            if job_id is None:
                return
            job = self.get(job_id)
            if job is None:
                continue
            with self._lock:
                if job.status != "queued":
                    continue
                job.status = "running"
                job.started = _now()
            self._run(job)

    def _finish(self, job: Job, status: str, **result: Any) -> None:
        with self._lock:
            job.result.update(result)
            job.status = status
            job.finished = _now()

    def _run(self, job: Job) -> None:
        def log(message: str) -> None:
            with self._lock:
                if job.cancel_requested:
                    raise KeyboardInterrupt
                job.lines.append(message)
                if job.kind == "channel":
                    update_progress(job.progress, message)
                    title = current_title(message)
                    if title:
                        job.current_video = title

        p = job.params
        try:
            if job.cancel_requested:
                raise KeyboardInterrupt
            llm = self._make_llm(job.settings)
            store = Store(self.output)
            if job.kind == "relabel":
                self._run_relabel(job, store, llm, log)
                return
            youtube = self._youtube_factory()
            labels = getattr(job.settings, "labels", None)
            labels_settings = labels if labels is not None and labels.enabled else None
            if job.kind == "video":
                res = self._process_video(
                    p["url"],
                    store=store,
                    youtube=youtube,
                    llm=llm,
                    lang=p["lang"],
                    **({"subtitle_kind": p["subtitle_kind"]} if p.get("subtitle_kind") else {}),
                    refresh_summary=p["refresh_summary"],
                    refresh_labels=p.get("refresh_labels", False),
                    labels_settings=labels_settings,
                    log=log,
                )
                if getattr(res, "status", "summarized") == "summarized":
                    self._finish(job, "done", summary_path=res.summary_path)
                else:
                    self._finish(
                        job,
                        "failed",
                        error=res.reason or "El vídeo no se pudo resumir.",
                        video_status=res.status,
                    )
            else:
                res = self._process_channel(
                    p["url"],
                    store=store,
                    youtube=youtube,
                    llm=llm,
                    lang=p["lang"],
                    refresh_summary=p["refresh_summary"],
                    refresh_labels=p.get("refresh_labels", False),
                    labels_settings=labels_settings,
                    limit=p["limit"],
                    log=log,
                    **({"video_ids": p["video_ids"]} if p.get("video_ids") else {}),
                )
                counts = {
                    "summarized": res.summarized,
                    "no_subtitles": res.no_subtitles,
                    "failed": res.failed,
                    "pending": res.pending,
                }
                index = str(res.index_path) if res.index_path else None
                with self._lock:
                    total = sum(counts.values())
                    job.progress.update(
                        total=total, done=total - res.pending, failed=res.failed
                    )
                self._finish(
                    job,
                    "stopped_by_provider" if res.stopped_by_provider else "done",
                    counts=counts,
                    index_path=index,
                )
        except KeyboardInterrupt:
            self._finish(job, "cancelled")
        except ProviderUnavailableError as error:
            self._finish(job, "stopped_by_provider", error=str(error))
        except AlgranoError as error:
            self._finish(job, "failed", error=str(error))
        except Exception as error:  # noqa: BLE001 - el trabajador no debe morir
            self._finish(job, "failed", error=f"{type(error).__name__}: {error}")

    def _run_relabel(self, job: Job, store: Store, llm: Any, log: Callable[[str], None]) -> None:
        p = job.params
        res = self._relabel(
            store,
            job.settings.labels,
            llm,
            channel=p["canal"],
            video=p["video"],
            only_pending=p["only_pending"],
            force=p["force"],
            log=log,
        )
        log(res.summary_line())
        if p["video"]:
            back = f"/c/{p['canal']}/{p['video']}"
        elif p["canal"]:
            back = f"/c/{p['canal']}"
        else:
            back = "/"
        self._finish(
            job,
            "stopped_by_provider" if res.stopped_by_provider else "done",
            relabel_counts=dict(res.counts),
            back_href=back,
            **({"error": res.error} if res.error else {}),
        )
