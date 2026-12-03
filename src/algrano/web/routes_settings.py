"""Ajustes: editor de algrano.toml."""

from __future__ import annotations

import math
import re
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from algrano.cli import resolve_settings
from algrano.config import DEFAULT_HARNESS, DEFAULT_TIMEOUT, Settings
from algrano.harnesses import HARNESSES
from algrano.labels import read_labels
from algrano.models import ConfigError
from algrano.relabel import chronological
from algrano.storage import Store
from algrano.web.config_io import backup_path, read_config, save_config

router = APIRouter()

DEFAULT_CONFIG = Path("algrano.toml")
HARNESS_KEYS = ("model", "reasoning_effort", "timeout", "bin")
FIELD_NAMES = ["harness", "timeout"] + [f"{h}.{k}" for h in HARNESSES for k in HARNESS_KEYS]
POR_DEFECTO = "por defecto"

# Mensaje de error -> nombre del campo del formulario al que corresponde.
# Los mensajes los generan `_parse_timeout`, `_data_from_fields` y `load_settings`/`save_config`.
_FIELD_ERRORS = [
    (re.compile(r"^El tiempo límite global\b"), "timeout"),
    (re.compile(r"^El tiempo límite de (\w+)\b"), r"\1.timeout"),
    (re.compile(r"^harness desconocido\b"), "harness"),
    (re.compile(r"^(\w+) no admite\b"), r"\1.reasoning_effort"),
    (re.compile(r"^timeout debe ser .*\[(\w+)\]\)\.$"), r"\1.timeout"),
    (re.compile(r"^timeout debe ser "), "timeout"),
]


def _text(value: Any) -> str:
    return "" if value is None else str(value)


def _field_for_error(message: str) -> str | None:
    """Campo del formulario al que corresponde un mensaje de validación, si se puede saber."""
    for pattern, template in _FIELD_ERRORS:
        match = pattern.match(message)
        if match:
            return match.expand(template)
    return None


def _fields_from_raw(raw: dict[str, Any]) -> dict[str, str]:
    """Valores del formulario a partir del TOML crudo."""
    fields = {"harness": _text(raw.get("harness")), "timeout": _text(raw.get("timeout"))}
    for name in HARNESSES:
        table = raw.get(name)
        table = table if isinstance(table, dict) else {}
        for key in HARNESS_KEYS:
            fields[f"{name}.{key}"] = _text(table.get(key))
    return fields


def _fields_from_form(form: dict[str, str]) -> dict[str, str]:
    return {name: form.get(name, "").strip() for name in FIELD_NAMES}


def _parse_timeout(text: str, label: str) -> float | int | None:
    if not text:
        return None
    try:
        value = float(text.replace(",", "."))
    except ValueError:
        raise ConfigError(f"{label} debe ser un número mayor que 0 (valor {text!r}).") from None
    if not math.isfinite(value) or value <= 0:
        raise ConfigError(f"{label} debe ser un número mayor que 0 (valor {text!r}).")
    return int(value) if value.is_integer() else value


def _data_from_fields(fields: dict[str, str]) -> dict[str, Any]:
    """Convierte los campos del formulario en el dict que escribe `save_config`."""
    data: dict[str, Any] = {}
    if fields["harness"]:
        data["harness"] = fields["harness"]
    timeout = _parse_timeout(fields["timeout"], "El tiempo límite global")
    if timeout is not None:
        data["timeout"] = timeout
    for name in HARNESSES:
        table: dict[str, Any] = {}
        for key in HARNESS_KEYS:
            value = fields[f"{name}.{key}"]
            if key == "timeout":
                value = _parse_timeout(value, f"El tiempo límite de {name}")
            if value not in (None, ""):
                table[key] = value
        if table:
            data[name] = table
    return data


def _effective_view(settings: Settings | None) -> dict[str, Any] | None:
    """Valores efectivos y su origen para cada campo. None si no se pudo cargar la config."""
    if settings is None:
        return None
    view: dict[str, Any] = {
        "harness": {
            "value": settings.harness,
            "origin": settings.origins.get(("", "harness"), POR_DEFECTO),
        },
        "timeout": {
            "value": _fmt(settings.timeout),
            "origin": settings.origins.get(("", "timeout"), POR_DEFECTO),
        },
    }
    for name, harness in HARNESSES.items():
        table = settings.table(name)
        # Sin timeout propio, el valor efectivo es el global y su origen también.
        timeout_key = (name, "timeout") if table.timeout is not None else ("", "timeout")
        timeout_origin = settings.origins.get(timeout_key, POR_DEFECTO)
        view[name] = {
            "model": {
                "value": table.model,
                "origin": settings.origins.get((name, "model"), POR_DEFECTO),
            },
            "reasoning_effort": {
                "value": table.reasoning_effort,
                "origin": settings.origins.get((name, "reasoning_effort"), POR_DEFECTO),
            },
            "timeout": {
                "value": _fmt(table.timeout if table.timeout is not None else settings.timeout),
                "origin": timeout_origin,
            },
            "bin": {
                "value": table.bin or harness.default_bin,
                "origin": settings.origins.get((name, "bin"), POR_DEFECTO),
            },
        }
    return view


def _overrides(view: dict[str, Any] | None) -> dict[str, dict[str, str]]:
    """Campos cuyo valor efectivo lo fija una variable de entorno o el `.env`.

    El origen de una variable es "variable ALGRANO_X" o "<.env> (ALGRANO_X)"; el de un valor
    del TOML es la ruta del archivo, sin variable."""
    overrides: dict[str, dict[str, str]] = {}
    if view is None:
        return overrides
    flat: dict[str, dict[str, Any]] = {"harness": view["harness"], "timeout": view["timeout"]}
    for name in HARNESSES:
        for key in HARNESS_KEYS:
            flat[f"{name}.{key}"] = view[name][key]
    for field_name, item in flat.items():
        origin = str(item["origin"])
        match = re.search(r"ALGRANO_[A-Z0-9_]+", origin)
        if match is None or "([" in origin:
            continue
        overrides[field_name] = {
            "kind": "env" if origin.startswith("variable ") else "dotenv",
            "var": match.group(0),
            "value": _text(item["value"]),
        }
    return overrides


def _fmt(value: float | int) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def _library_stats(request: Request) -> dict[str, int]:
    """Síntesis afectadas por «Reclasificar todo» (las de edición manual se conservan)."""
    store = Store(request.app.state.output)
    total = manual = 0
    for channel_dir, meta in store.channels():
        for _video_id, slug in chronological(store, channel_dir, meta):
            total += 1
            labels = read_labels(store, channel_dir, slug)
            if labels is not None and labels.source == "manual":
                manual += 1
    return {"total": total, "manual": manual, "affected": total - manual}


def _render(
    request: Request,
    fields: dict[str, str] | None = None,
    errors: list[str] | None = None,
    field_errors: dict[str, str] | None = None,
    ok: bool = False,
    status: int = 200,
) -> HTMLResponse:
    config_path = request.app.state.config_path or DEFAULT_CONFIG
    errors = list(errors or [])

    settings: Settings | None = None
    try:
        settings = resolve_settings(request.app.state.config_path)
    except ConfigError as exc:
        errors.append(str(exc))

    if fields is None:
        try:
            raw = read_config(config_path)
        except ConfigError as exc:
            raw = {}
            if str(exc) not in errors:
                errors.append(str(exc))
        fields = _fields_from_raw(raw)

    view = _effective_view(settings)
    overrides = _overrides(view)
    bin_found = {}
    for name, harness in HARNESSES.items():
        if view is not None:
            path = view[name]["bin"]["value"]
        else:
            path = fields.get(f"{name}.bin") or harness.default_bin
        bin_found[name] = shutil.which(path) is not None

    # Motor que usará el próximo trabajo: el activo, con los valores ya resueltos (incluido .env).
    if settings is not None:
        active_name = settings.harness
    else:
        active_name = fields.get("harness") or DEFAULT_HARNESS
    next_job = None
    if settings is not None:
        active = settings.active()
        next_job = {
            "motor": HARNESSES[active.harness].label,
            "modelo": active.model or POR_DEFECTO,
        }
    # Valores guardados que una variable de entorno sobrescribe (se avisa tras guardar).
    overridden_saved = sorted({ov["var"] for name, ov in overrides.items() if fields.get(name)})

    harness_cards = sorted(HARNESSES.items(), key=lambda item: item[0] != active_name)
    error_harnesses = sorted(
        {name.split(".", 1)[0] for name in (field_errors or {})} & set(HARNESSES)
    )

    context = {
        "active": "settings",
        "path": str(config_path),
        "backup": str(backup_path(config_path)),
        "fields": fields,
        "errors": errors,
        "field_errors": field_errors or {},
        "error_harnesses": error_harnesses,
        "ok": ok,
        "next_job": next_job,
        "overridden_saved": overridden_saved,
        "settings": settings,
        "view": view,
        "overrides": overrides,
        "bin_found": bin_found,
        "harnesses": HARNESSES,
        "harness_cards": harness_cards,
        "active_name": active_name,
        "relabel": {**_library_stats(request), "engine": HARNESSES[active_name].label},
        "default_harness": DEFAULT_HARNESS,
        "default_timeout": _fmt(DEFAULT_TIMEOUT),
    }
    return request.app.state.templates.TemplateResponse(
        request, "settings.html", context, status_code=status
    )


@router.get("/ajustes", response_class=HTMLResponse)
def settings_page(request: Request, ok: str | None = None) -> HTMLResponse:
    return _render(request, ok=bool(ok))


@router.post("/ajustes", response_model=None)
async def save_settings(request: Request) -> HTMLResponse | RedirectResponse:
    body = (await request.body()).decode("utf-8", errors="replace")
    form = {key: values[0] for key, values in parse_qs(body, keep_blank_values=True).items()}
    fields = _fields_from_form(form)
    config_path = request.app.state.config_path or DEFAULT_CONFIG
    try:
        save_config(config_path, _data_from_fields(fields))
    except ConfigError as exc:
        message = str(exc)
        field = _field_for_error(message)
        if field is not None:
            return _render(request, fields=fields, field_errors={field: message}, status=400)
        return _render(request, fields=fields, errors=[message], status=400)
    return RedirectResponse("/ajustes?ok=1", status_code=303)
