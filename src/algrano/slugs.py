"""Slugs para carpetas de canal y nombres de Markdown."""

from __future__ import annotations

from collections.abc import Iterable


def slugify(text: str, fallback: str) -> str:
    """Minúsculas, sin tildes ni diacríticos (NFKD), solo [a-z0-9] unidos por un único guion,
    sin guiones en los extremos, longitud máxima 80 (cortando en un guion si es posible).
    Si el resultado queda vacío, devuelve `fallback`.
    Ej.: 'Vídeo guay de IA' -> 'video-guay-de-ia'."""
    raise NotImplementedError


def assign_slug(base: str, taken: Iterable[str]) -> str:
    """Devuelve `base` si no está en `taken`; si no, base-2, base-3... el primero libre."""
    raise NotImplementedError
