"""Slugs para carpetas de canal y nombres de Markdown."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

MAX_LENGTH = 80

_SEPARATORS = re.compile(r"[^a-z0-9]+")


def slugify(text: str, fallback: str) -> str:
    """Minúsculas, sin tildes ni diacríticos (NFKD), solo [a-z0-9] unidos por un único guion,
    sin guiones en los extremos, longitud máxima 80 (cortando en un guion si es posible).
    Si el resultado queda vacío, devuelve `fallback`.
    Ej.: 'Vídeo guay de IA' -> 'video-guay-de-ia'."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    without_marks = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    slug = _SEPARATORS.sub("-", without_marks).strip("-")

    if len(slug) > MAX_LENGTH:
        last_hyphen = slug.rfind("-", 0, MAX_LENGTH + 1)
        slug = slug[:last_hyphen] if last_hyphen > 0 else slug[:MAX_LENGTH]
        slug = slug.rstrip("-")

    return slug or fallback


def assign_slug(base: str, taken: Iterable[str]) -> str:
    """Devuelve `base` si no está en `taken`; si no, base-2, base-3... el primero libre."""
    used = set(taken)
    if base not in used:
        return base
    n = 2
    while f"{base}-{n}" in used:
        n += 1
    return f"{base}-{n}"
