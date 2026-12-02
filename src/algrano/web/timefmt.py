"""Formato de tiempo relativo en español para la interfaz."""

from __future__ import annotations

from datetime import datetime


def relative_time(value: datetime | None, now: datetime | None = None) -> str:
    """'ahora', 'hace 3 min', 'hace 2 h'; pasado un día, 'dd/mm HH:MM'."""
    if value is None:
        return "—"
    now = now or datetime.now(value.tzinfo)
    seconds = int((now - value).total_seconds())
    if seconds < 0:
        seconds = 0
    if seconds < 45:
        return "ahora"
    if seconds < 3600:
        return f"hace {max(1, round(seconds / 60))} min"
    if seconds < 86400:
        return f"hace {seconds // 3600} h"
    return value.strftime("%d/%m %H:%M")
