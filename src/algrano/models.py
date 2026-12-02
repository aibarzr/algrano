"""Tipos compartidos entre módulos. Contrato estable: no cambiar firmas sin coordinarlo."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

Origin = Literal["manual", "auto"]


# --------------------------------------------------------------------------- errores


class AlgranoError(Exception):
    """Base de todos los errores esperados. La CLI los muestra sin traza."""


class InvalidURLError(AlgranoError):
    """La URL no es un vídeo ni un canal de YouTube reconocible."""


class NoSubtitlesError(AlgranoError):
    """El vídeo no tiene una pista compatible."""

    def __init__(self, message: str, available_langs: list[str] | None = None) -> None:
        super().__init__(message)
        self.available_langs = available_langs or []


class VideoError(AlgranoError):
    """Error propio de un vídeo (privado, eliminado, descarga fallida...)."""


class ProviderError(AlgranoError):
    """Fallo puntual del proveedor de IA (respuesta inválida, timeout, error de salida)."""


class ProviderUnavailableError(ProviderError):
    """El proveedor no está disponible: límite de uso, sin sesión, binario ausente.
    En un lote de canal obliga a detener el recorrido."""


class InvalidSummaryError(ProviderError):
    """La respuesta del modelo no cumple el esquema o cita segmentos inexistentes."""


# --------------------------------------------------------------------------- referencias


@dataclass(frozen=True)
class VideoRef:
    video_id: str  # 11 caracteres [A-Za-z0-9_-]
    url: str  # canónica: https://www.youtube.com/watch?v=<id>


@dataclass(frozen=True)
class ChannelRef:
    url: str  # normalizada: https://www.youtube.com/@handle o /channel/<UC...>
    handle: str | None = None  # sin "@"
    channel_id: str | None = None  # "UC..." si venía en la URL


# --------------------------------------------------------------------------- metadatos


@dataclass(frozen=True)
class Track:
    lang: str  # código tal como lo da YouTube: "es", "es-419", "en-US"...
    origin: Origin
    url: str  # URL de descarga del formato json3
    name: str | None = None

    @property
    def key(self) -> str:
        """Nombre de la carpeta de la pista, p. ej. "es-manual"."""
        return f"{self.lang}-{self.origin}"


@dataclass
class VideoMeta:
    video_id: str
    title: str
    url: str  # canónica
    channel_id: str
    channel_name: str
    upload_date: str | None = None  # "YYYYMMDD"
    duration: int | None = None  # segundos
    tracks: list[Track] = field(default_factory=list)  # solo pistas con json3

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> VideoMeta:
        data = dict(data)
        data["tracks"] = [Track(**t) for t in data.get("tracks", [])]
        return cls(**data)


# --------------------------------------------------------------------------- transcripción


@dataclass(frozen=True)
class Segment:
    id: int  # estable dentro de la pista, empieza en 1
    start_ms: int
    text: str


@dataclass
class Transcript:
    video_id: str
    title: str
    url: str  # canónica
    lang: str
    origin: Origin
    segments: list[Segment]

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Transcript:
        data = dict(data)
        data["segments"] = [Segment(**s) for s in data["segments"]]
        return cls(**data)


# --------------------------------------------------------------------------- resumen


@dataclass
class Point:
    text: str
    segment_ids: list[int]


@dataclass
class Summary:
    central_idea: str
    key_points: list[Point]  # máximo 5
    examples: list[Point] = field(default_factory=list)
    overview: list[Point] = field(default_factory=list)  # párrafos del resumen detallado

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Summary:
        return cls(
            central_idea=data["central_idea"],
            key_points=[Point(**p) for p in data.get("key_points", [])],
            examples=[Point(**p) for p in data.get("examples", [])],
            overview=[Point(**p) for p in data.get("overview", [])],
        )


# --------------------------------------------------------------------------- etiquetas

ChannelFit = Literal["habitual", "excepcion", "sin_referencia"]
LabelSource = Literal["auto", "manual"]
_CHANNEL_FITS = ("habitual", "excepcion", "sin_referencia")


@dataclass
class Labels:
    """Categoría (una) y etiquetas de un vídeo. Se guarda por vídeo, no por pista."""

    category: str | None
    tags: list[str]
    source: LabelSource = "auto"
    channel_fit: ChannelFit = "sin_referencia"
    reason: str | None = None
    new_category: bool = False
    classified_at: str | None = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> Labels:
        """Tolerante: ignora claves desconocidas y usa valores por defecto si faltan."""
        category = data.get("category")
        tags = data.get("tags")
        source = data.get("source")
        fit = data.get("channel_fit")
        reason = data.get("reason")
        classified_at = data.get("classified_at")
        return cls(
            category=category if isinstance(category, str) and category else None,
            tags=[t for t in tags if isinstance(t, str)] if isinstance(tags, list) else [],
            source="manual" if source == "manual" else "auto",
            channel_fit=fit if fit in _CHANNEL_FITS else "sin_referencia",
            reason=reason if isinstance(reason, str) else None,
            new_category=data.get("new_category") is True,
            classified_at=classified_at if isinstance(classified_at, str) else None,
        )


# --------------------------------------------------------------------------- resultados

VideoStatus = Literal["pending", "summarized", "no_subtitles", "failed"]


@dataclass
class VideoResult:
    video_id: str
    status: VideoStatus
    summary_path: str | None = None  # ruta del Markdown visible
    reason: str | None = None
    central_idea: str | None = None
    title: str | None = None  # título original del vídeo (no traducido)
    upload_date: str | None = None  # "YYYYMMDD" exacta de los metadatos del vídeo
    category: str | None = None
    tags: list[str] = field(default_factory=list)


class ConfigError(AlgranoError):
    """Configuración inválida (algrano.toml, .env o variables de entorno)."""
