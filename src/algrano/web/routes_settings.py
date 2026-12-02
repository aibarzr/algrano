"""Ajustes: editor de algrano.toml."""

from __future__ import annotations

import math
import shutil
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, RedirectResponse

from algrano.cli import resolve_settings
from algrano.config import DEFAULT_HARNESS, DEFAULT_TIMEOUT, Settings
from algrano.harnesses import HARNESSES
from algrano.models import ConfigError
from algrano.web.config_io import read_config, save_config

router = APIRouter()

DEFAULT_CONFIG = Path("algrano.toml")
HARNESS_KEYS = ("model", "reasoning_effort", "timeout", "bin")
FIELD_NAMES = ["harness", "timeout"] + [f"{h}.{k}" for h in HARNESSES for k in HARNESS_KEYS]
POR_DEFECTO = "por defecto"


def _text(value: Any) -> str:
    return "" if value is None else str(value)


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


def _fmt(value: float | int) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def _render(
    request: Request,
    fields: dict[str, str] | None = None,
    errors: list[str] | None = None,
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
    bin_found = {}
    for name, harness in HARNESSES.items():
        if view is not None:
            path = view[name]["bin"]["value"]
        else:
            path = fields.get(f"{name}.bin") or harness.default_bin
        bin_found[name] = shutil.which(path) is not None

    context = {
        "active": "settings",
        "path": str(config_path),
        "fields": fields,
        "errors": errors,
        "ok": ok,
        "settings": settings,
        "view": view,
        "bin_found": bin_found,
        "harnesses": HARNESSES,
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
        return _render(request, fields=fields, errors=[str(exc)], status=400)
    return RedirectResponse("/ajustes?ok=1", status_code=303)
