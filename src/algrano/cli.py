"""Interfaz de línea de comandos."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from algrano import labels as labels_mod
from algrano.channel import process_channel
from algrano.config import Settings, load_settings
from algrano.harnesses import HARNESSES, get_harness, make_llm
from algrano.index import write_index
from algrano.models import AlgranoError, ProviderUnavailableError
from algrano.pipeline import Log, process_video
from algrano.storage import Store, catalog_path, read_json, write_json
from algrano.urls import classify_url
from algrano.youtube import YouTube

_ALL_EFFORTS = ("low", "medium", "high", "xhigh", "max")
REASONING_EFFORTS = tuple(
    e for e in _ALL_EFFORTS if any(e in h.efforts for h in HARNESSES.values())
)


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
        "--refresh-labels",
        action="store_true",
        help="vuelve a clasificar (categoría y etiquetas) con el resumen guardado",
    )
    parser.add_argument(
        "--no-labels",
        action="store_true",
        help="no clasifica los vídeos en categorías y etiquetas",
    )
    parser.add_argument(
        "--limit", type=_positive_int, help="número máximo de vídeos recientes (solo canales)"
    )
    parser.add_argument(
        "--output", default="output", help="carpeta de salida (por defecto: output)"
    )
    parser.add_argument(
        "--harness",
        choices=tuple(HARNESSES),
        help="CLI de agente que genera el resumen (por defecto: codex)",
    )
    parser.add_argument(
        "--model",
        "--codex-model",
        dest="model",
        help="modelo que usará el harness activo",
    )
    parser.add_argument(
        "--reasoning-effort",
        "--reasoning",
        dest="reasoning_effort",
        choices=REASONING_EFFORTS,
        help="esfuerzo de razonamiento (los valores admitidos dependen del harness)",
    )
    parser.add_argument(
        "--timeout",
        type=_positive_float,
        default=None,
        help="tiempo límite de cada llamada al harness, en segundos "
        "(sobrescribe la configuración; por defecto: 600)",
    )
    parser.add_argument(
        "--config", help="ruta del archivo TOML de configuración (por defecto: algrano.toml)"
    )
    return parser


def _labels_settings(args: argparse.Namespace, settings: Settings):
    return None if args.no_labels else settings.labels


def run_channel(args: argparse.Namespace, settings: Settings, log: Log) -> int:
    result = process_channel(
        args.url,
        store=Store(Path(args.output)),
        youtube=YouTube(),
        llm=make_llm(settings),
        lang=args.lang,
        refresh_summary=args.refresh_summary,
        labels_settings=_labels_settings(args, settings),
        refresh_labels=args.refresh_labels,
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
            f"algrano: error: {get_harness(settings.harness).label} no está disponible "
            "(límite de uso o sesión). "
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
        llm=make_llm(settings),
        lang=args.lang,
        refresh_summary=args.refresh_summary,
        labels_settings=_labels_settings(args, settings),
        refresh_labels=args.refresh_labels,
        log=log,
    )
    print(result.summary_path)
    return 0


def resolve_settings(
    config_path: Path | None,
    harness: str | None = None,
    model: str | None = None,
    reasoning_effort: str | None = None,
    timeout: float | None = None,
) -> Settings:
    """Carga la configuración y aplica los overrides. No imprime; los avisos van en `warnings`."""
    settings = load_settings(config_path)
    return settings.override(
        harness=harness, model=model, reasoning_effort=reasoning_effort, timeout=timeout
    )


def build_ui_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="algrano ui", description="Abre la interfaz web local de AlGrano."
    )
    parser.add_argument(
        "--output", default="output", help="carpeta de salida (por defecto: output)"
    )
    parser.add_argument(
        "--config", help="ruta del archivo TOML de configuración (por defecto: algrano.toml)"
    )
    parser.add_argument(
        "--port", type=_positive_int, default=8765, help="puerto local (por defecto: 8765)"
    )
    parser.add_argument(
        "--no-browser", action="store_true", help="no abre el navegador automáticamente"
    )
    return parser


def run_ui(argv: list[str]) -> int:
    args = build_ui_parser().parse_args(argv)
    from algrano.web.app import serve

    try:
        serve(
            Path(args.output),
            Path(args.config) if args.config else None,
            args.port,
            not args.no_browser,
        )
    except KeyboardInterrupt:
        return 130
    return 0


def _add_common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--output", default="output", help="carpeta de salida (por defecto: output)"
    )
    parser.add_argument("--canal", help="limita la operación a un canal (su carpeta o slug)")


def build_tags_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="algrano etiquetas", description="Lista las categorías y etiquetas con sus recuentos."
    )
    _add_common(parser)
    return parser


def build_relabel_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="algrano reclasificar",
        description="Clasifica de nuevo los vídeos ya resumidos (en orden cronológico).",
    )
    _add_common(parser)
    parser.add_argument(
        "--solo-pendientes", action="store_true", help="solo los vídeos sin etiquetas"
    )
    parser.add_argument(
        "--force", action="store_true", help="sobrescribe también las etiquetas editadas a mano"
    )
    parser.add_argument("--harness", choices=tuple(HARNESSES), help="CLI de agente a usar")
    parser.add_argument("--model", help="modelo que usará el harness activo")
    parser.add_argument(
        "--reasoning-effort",
        "--reasoning",
        dest="reasoning_effort",
        choices=REASONING_EFFORTS,
        help="esfuerzo de razonamiento",
    )
    parser.add_argument(
        "--timeout", type=_positive_float, default=None, help="tiempo límite por llamada (s)"
    )
    parser.add_argument("--config", help="ruta del archivo TOML de configuración")
    return parser


def _select_channels(store: Store, slug: str | None) -> list[tuple[Path, dict]]:
    channels = store.channels()
    if slug is None:
        return channels
    chosen = [(d, m) for d, m in channels if slug in (d.name, m.get("slug"))]
    if not chosen:
        raise AlgranoError(f"No existe el canal {slug!r} en {store.root}.")
    return chosen


def _channel_slugs(meta: dict) -> list[str]:
    videos = meta.get("videos")
    return sorted({str(v) for v in videos.values()}) if isinstance(videos, dict) else []


def run_tags(argv: list[str]) -> int:
    args = build_tags_parser().parse_args(argv)
    store = Store(Path(args.output))
    try:
        channels = _select_channels(store, args.canal)
    except AlgranoError as error:
        print(f"algrano: error: {error}", file=sys.stderr)
        return 1
    categories: dict[str, int] = {}
    tags: dict[str, int] = {}
    for channel_dir, meta in channels:
        for slug in _channel_slugs(meta):
            found = labels_mod.read_labels(store, channel_dir, slug)
            if found is None:
                continue
            if found.category:
                categories[found.category] = categories.get(found.category, 0) + 1
            for tag in set(found.tags):
                tags[tag] = tags.get(tag, 0) + 1

    def ranked(counts: dict[str, int]) -> list[tuple[str, int]]:
        return sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))

    print("Categorías:")
    for name, count in ranked(categories):
        print(f"  {count:>4}  {name}")
    if not categories:
        print("  (ninguna)")
    print("Etiquetas:")
    for name, count in ranked(tags):
        print(f"  {count:>4}  {name}")
    if not tags:
        print("  (ninguna)")
    return 0


def _chronological(store: Store, channel_dir: Path, meta: dict) -> list[tuple[str, str]]:
    """(video_id, slug) con resumen, por fecha de subida ascendente y sin fecha al final."""
    videos = meta.get("videos")
    items = []
    for video_id, slug in videos.items() if isinstance(videos, dict) else []:
        slug = str(slug)
        if not store.summary_tracks(channel_dir, slug):
            continue
        try:
            info = read_json(store.video_dir(channel_dir, slug) / "video.json")
        except (OSError, ValueError):
            info = None
        date = info.get("upload_date") if isinstance(info, dict) else None
        date = date if isinstance(date, str) and date else None
        items.append((date is None, date or "", slug, str(video_id)))
    items.sort()
    return [(video_id, slug) for _, _, slug, video_id in items]


def run_relabel(argv: list[str]) -> int:
    args = build_relabel_parser().parse_args(argv)

    def log(message: str) -> None:
        print(f"algrano: {message}", file=sys.stderr)

    try:
        settings = resolve_settings(
            Path(args.config) if args.config else None,
            args.harness,
            args.model,
            args.reasoning_effort,
            args.timeout,
        )
        for warning in settings.warnings:
            print(f"algrano: {warning}", file=sys.stderr)
        store = Store(Path(args.output))
        channels = _select_channels(store, args.canal)
        llm = make_llm(settings)
    except AlgranoError as error:
        print(f"algrano: error: {error}", file=sys.stderr)
        return 1

    counts = {"clasificados": 0, "omitidos": 0, "manuales": 0, "fallidos": 0}
    stopped = False
    try:
        for channel_dir, meta in channels:
            cpath = catalog_path(channel_dir)
            try:
                catalog = read_json(cpath)
            except (OSError, ValueError):
                catalog = None
            if not isinstance(catalog, dict) or not isinstance(catalog.get("videos"), dict):
                catalog = None
            by_slug = {}
            if catalog is not None:
                by_slug = {
                    Path(str(v.get("summary_file"))).stem: v
                    for v in catalog["videos"].values()
                    if isinstance(v, dict) and v.get("summary_file")
                }
            log(f"Canal: {meta.get('name') or channel_dir.name}")
            for video_id, slug in _chronological(store, channel_dir, meta):
                existing = labels_mod.read_labels(store, channel_dir, slug)
                if existing is not None and args.solo_pendientes:
                    counts["omitidos"] += 1
                    continue
                if existing is not None and existing.source == "manual" and not args.force:
                    counts["manuales"] += 1
                    continue
                log(f"{slug}")
                try:
                    result = labels_mod.label_video(
                        store,
                        settings.labels,
                        channel_dir,
                        slug,
                        llm,
                        refresh=True,
                        force=args.force,
                        log=log,
                    )
                except ProviderUnavailableError as exc:
                    log(f"Proveedor no disponible; se detiene: {exc}")
                    stopped = True
                    break
                if result is None:
                    counts["fallidos"] += 1
                    continue
                counts["clasificados"] += 1
                item = catalog["videos"].get(video_id) if catalog is not None else None
                if item is None:
                    item = by_slug.get(slug)
                if item is not None:
                    item["category"] = result.category
                    item["tags"] = list(result.tags)
            if catalog is not None:
                write_json(cpath, catalog)
                write_index(
                    channel_dir,
                    str(catalog.get("channel_name") or meta.get("name") or channel_dir.name),
                    catalog,
                    profile=labels_mod.channel_profile(store, channel_dir),
                )
            if stopped:
                break
    except KeyboardInterrupt:
        print("algrano: interrumpido.", file=sys.stderr)
        return 130
    print(
        f"algrano: Clasificados: {counts['clasificados']} · Omitidos: {counts['omitidos']}"
        f" · Manuales conservados: {counts['manuales']} · Fallidos: {counts['fallidos']}",
        file=sys.stderr,
    )
    if stopped:
        print(
            f"algrano: error: {get_harness(settings.harness).label} no está disponible "
            "(límite de uso o sesión). Vuelve a ejecutar más tarde.",
            file=sys.stderr,
        )
        return 1
    return 0


def main(argv: list[str] | None = None) -> int:
    raw = sys.argv[1:] if argv is None else argv
    if raw and raw[0] == "ui":
        return run_ui(list(raw[1:]))
    if raw and raw[0] == "etiquetas":
        return run_tags(list(raw[1:]))
    if raw and raw[0] == "reclasificar":
        return run_relabel(list(raw[1:]))
    args = build_parser().parse_args(raw)

    def log(message: str) -> None:
        print(f"algrano: {message}", file=sys.stderr)

    try:
        settings = resolve_settings(
            Path(args.config) if args.config else None,
            args.harness,
            args.model,
            args.reasoning_effort,
            args.timeout,
        )
        for warning in settings.warnings:
            print(f"algrano: {warning}", file=sys.stderr)
        kind = classify_url(args.url)
        active = settings.active()
        label = get_harness(active.harness).label
        log(
            f"Harness: {label}"
            f" · Modelo: {active.model or f'por defecto de {label}'}"
            f" · Razonamiento: {active.reasoning_effort or f'por defecto de {label}'}"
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
