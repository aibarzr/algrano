"""Formato de tiempo relativo en español para la interfaz."""

from __future__ import annotations

from datetime import date, datetime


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


_MESES = ("ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic")


def fecha(value: date | datetime | str | None) -> str:
    """Fecha corta en español: '1 dic 2026'. Acepta date, datetime o texto ISO/AAAAMMDD."""
    if value is None or value == "":
        return "—"
    if isinstance(value, datetime):
        value = value.date()
    if isinstance(value, str):
        text = value.strip()
        try:
            if len(text) == 8 and text.isdigit():
                value = date(int(text[:4]), int(text[4:6]), int(text[6:8]))
            else:
                value = date.fromisoformat(text[:10])
        except ValueError:
            return "—"
    return f"{value.day} {_MESES[value.month - 1]} {value.year}"
