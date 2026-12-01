"""Interfaz de línea de comandos."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from algrano.channel import process_channel
from algrano.config import REASONING_EFFORTS, Settings, load_settings
from algrano.models import AlgranoError
from algrano.pipeline import Log, default_llm, process_video
from algrano.storage import Store
from algrano.urls import classify_url
from algrano.youtube import YouTube


def _positive_int(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"no es un entero: {value!r}") from None
    if number < 1:
        raise argparse.ArgumentTypeError("debe ser un entero mayor o igual que 1")
    return number


def _positive_float(value: str) -> float:
    try:
        number = float(value)
    except ValueError:
        raise argparse.ArgumentTypeError(f"no es un número: {value!r}") from None
    if not number > 0:
        raise argparse.ArgumentTypeError("debe ser un número mayor que 0")
    return number


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="algrano",
        description="Resume un vídeo de YouTube con enlaces a los momentos clave.",
    )
    parser.add_argument("url", help="URL de un vídeo o de un canal de YouTube")
    parser.add_argument(
        "--lang", help="idioma de la pista de subtítulos (por defecto es, luego en)"
    )
    parser.add_argument(
        "--refresh-summary",
        action="store_true",
        help="vuelve a generar el resumen con la transcripción guardada",
    )
    parser.add_argument(
        "--limit", type=_positive_int, help="número máximo de vídeos recientes (solo canales)"
    )
    parser.add_argument(
        "--output", default="output", help="carpeta de salida (por defecto: output)"
    )
    parser.add_argument(
        "--model",
        "--codex-model",
        dest="model",
        help="modelo que usará Codex CLI",
    )
    parser.add_argument(
        "--reasoning-effort",
        "--reasoning",
        dest="reasoning_effort",
        choices=REASONING_EFFORTS,
        help="esfuerzo de razonamiento de Codex",
    )
    parser.add_argument(
        "--timeout",
        type=_positive_float,
        default=None,
        help="tiempo límite de cada llamada a Codex, en segundos "
        "(sobrescribe la configuración; por defecto: 600)",
    )
    parser.add_argument(
        "--config", help="ruta del archivo TOML de configuración (por defecto: algrano.toml)"
    )
    return parser


def _llm(settings: Settings):
    return default_llm(
        timeout=settings.timeout,
        model=settings.model,
        reasoning_effort=settings.reasoning_effort,
    )


def run_channel(args: argparse.Namespace, settings: Settings, log: Log) -> int:
    result = process_channel(
        args.url,
        store=Store(Path(args.output)),
        youtube=YouTube(),
        llm=_llm(settings),
        lang=args.lang,
        refresh_summary=args.refresh_summary,
        limit=args.limit,
        log=log,
    )
    print(result.index_path)
    print(
        f"algrano: Resumidos: {result.summarized} · Sin subtítulos: {result.no_subtitles}"
        f" · Fallidos: {result.failed} · Pendientes: {result.pending}",
        file=sys.stderr,
    )
    if result.stopped_by_provider:
        print(
            "algrano: error: Codex no está disponible (límite de uso o sesión). "
            "Los vídeos restantes quedan pendientes; vuelve a ejecutar más tarde.",
            file=sys.stderr,
        )
        return 1
    return 0


def run_video(args: argparse.Namespace, settings: Settings, log: Log) -> int:
    if args.limit is not None:
        log("aviso: --limit solo se aplica a canales; se ignora.")
    result = process_video(
        args.url,
        store=Store(Path(args.output)),
        youtube=YouTube(),
        llm=_llm(settings),
        lang=args.lang,
        refresh_summary=args.refresh_summary,
        log=log,
    )
    print(result.summary_path)
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    def log(message: str) -> None:
        print(f"algrano: {message}", file=sys.stderr)

    try:
        settings = load_settings(Path(args.config) if args.config else None).override(
            model=args.model,
            reasoning_effort=args.reasoning_effort,
            timeout=args.timeout,
        )
        kind = classify_url(args.url)
        log(
            f"Modelo: {settings.model or 'por defecto de Codex'}"
            f" · Razonamiento: {settings.reasoning_effort or 'por defecto de Codex'}"
        )
        if kind == "video":
            return run_video(args, settings, log)
        return run_channel(args, settings, log)
    except AlgranoError as error:
        print(f"algrano: error: {error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("algrano: interrumpido.", file=sys.stderr)
        return 130
