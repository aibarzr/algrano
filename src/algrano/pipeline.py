"""Flujo completo de un vídeo: metadatos, pista, transcripción, resumen y Markdown."""

from __future__ import annotations

from collections.abc import Callable
from functools import partial
from typing import Any

from algrano.codex import LLM, run_codex
from algrano.models import NoSubtitlesError, Summary, Transcript, VideoResult
from algrano.render import render_markdown
from algrano.storage import (
    Store,
    read_json,
    subtitles_path,
    summary_json_path,
    track_markdown_path,
    transcript_path,
    write_atomic,
    write_json,
)
from algrano.summarize import summarize
from algrano.transcript import build_transcript, parse_json3
from algrano.urls import parse_video_url
from algrano.youtube import YouTube, select_track

Log = Callable[[str], None]


def default_llm(
    timeout: float = 600, model: str | None = None, reasoning_effort: str | None = None
) -> LLM:
    """LLM basado en Codex CLI."""
    return partial(run_codex, timeout=timeout, model=model, reasoning_effort=reasoning_effort)


def _load_transcript(track_dir, meta, track, youtube: YouTube, log: Log) -> Transcript:
    existing = read_json(transcript_path(track_dir))
    if existing is not None:
        log("Reutilizando transcripción")
        transcript = Transcript.from_dict(existing)
    else:
        sub_path = subtitles_path(track_dir)
        if sub_path.exists():
            log("Reutilizando subtítulos descargados")
            raw = sub_path.read_bytes()
        else:
            log("Descargando subtítulos…")
            raw = youtube.download_track(track)
            write_atomic(sub_path, raw)
        log("Normalizando transcripción…")
        transcript = build_transcript(meta, track, parse_json3(raw))
        if transcript.segments:
            write_json(transcript_path(track_dir), transcript.to_dict())
    if not transcript.segments:
        raise NoSubtitlesError(
            f"La pista {track.key} no contiene texto.", available_langs=[track.lang]
        )
    return transcript


def process_video(
    url: str,
    *,
    store: Store,
    youtube: YouTube,
    llm: LLM,
    lang: str | None = None,
    refresh_summary: bool = False,
    log: Log = lambda _m: None,
) -> VideoResult:
    ref = parse_video_url(url)
    log("Obteniendo metadatos…")
    meta = youtube.video_meta(ref.url)
    channel_dir = store.channel_dir(meta.channel_id, meta.channel_name)
    slug = store.video_slug(channel_dir, meta.video_id, meta.title)
    store.save_video_meta(channel_dir, slug, meta)

    track = select_track(meta, lang)
    log(f"Pista: {track.key}")
    tdir = store.track_dir(channel_dir, slug, track)

    transcript = _load_transcript(tdir, meta, track, youtube, log)

    existing: Any = None if refresh_summary else read_json(summary_json_path(tdir))
    if existing is not None:
        log("Reutilizando resumen")
        summary = Summary.from_dict(existing)
    else:
        log("Generando resumen con Codex…")
        summary = summarize(transcript, llm, log=log)
        write_json(summary_json_path(tdir), summary.to_dict())

    log("Escribiendo Markdown…")
    markdown = render_markdown(transcript, summary)
    write_atomic(track_markdown_path(tdir, slug), markdown)
    visible = store.visible_summary_path(channel_dir, slug)
    write_atomic(visible, markdown)
    return VideoResult(
        meta.video_id,
        "summarized",
        summary_path=str(visible),
        central_idea=summary.central_idea,
        title=meta.title,
        upload_date=meta.upload_date,
    )
