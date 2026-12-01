"""Rutas, escritura atómica y registro de slugs en output/.

Diseño:
output/<canal-slug>/<video-slug>.md                 Markdown visible
output/<canal-slug>/_indice.md                      índice (fase 2)
output/<canal-slug>/.algrano/canal.json
    {"channel_id", "name", "slug", "videos": {video_id: video_slug}}
output/<canal-slug>/.algrano/catalog.json           catálogo (fase 2)
output/<canal-slug>/.algrano/<video-slug>/video.json  VideoMeta.to_dict() + {"slug": ...}
output/<canal-slug>/.algrano/<video-slug>/<lang>-<origin>/subtitles.json3
                                                    .../transcript.json  Transcript.to_dict()
                                                    .../summary.json     Summary.to_dict()
                                                    .../<video-slug>.md  Markdown de esa pista
"""

from __future__ import annotations

from pathlib import Path

from algrano.models import Track, VideoMeta


def write_atomic(path: Path, data: str | bytes) -> None:
    """Crea directorios padre, escribe a un temporal en el mismo directorio, fsync y os.replace."""
    raise NotImplementedError


def write_json(path: Path, data: object) -> None:
    """JSON UTF-8 indentado (ensure_ascii=False) vía write_atomic."""
    raise NotImplementedError


def read_json(path: Path) -> object | None:
    """None si no existe."""
    raise NotImplementedError


class Store:
    def __init__(self, root: Path) -> None:
        self.root = root

    def channel_dir(self, channel_id: str, channel_name: str) -> Path:
        """Busca en root/*/.algrano/canal.json un canal con ese channel_id y reutiliza su carpeta
        (aunque el nombre haya cambiado). Si no existe, asigna slugify(name, 'canal') evitando
        colisiones con carpetas existentes en root, crea canal.json y devuelve la carpeta."""
        raise NotImplementedError

    def video_slug(self, channel_dir: Path, video_id: str, title: str) -> str:
        """Reutiliza el slug registrado en canal.json['videos'] para video_id; si no hay,
        asigna slugify(title, 'video') evitando los slugs ya registrados,
        lo guarda y lo devuelve."""
        raise NotImplementedError

    def video_dir(self, channel_dir: Path, video_slug: str) -> Path:
        """channel_dir/.algrano/<video_slug>"""
        raise NotImplementedError

    def track_dir(self, channel_dir: Path, video_slug: str, track: Track) -> Path:
        """video_dir/<track.key>"""
        raise NotImplementedError

    def visible_summary_path(self, channel_dir: Path, video_slug: str) -> Path:
        """channel_dir/<video_slug>.md"""
        raise NotImplementedError

    def save_video_meta(self, channel_dir: Path, video_slug: str, meta: VideoMeta) -> None:
        """Escribe video.json."""
        raise NotImplementedError

    def find_video(self, video_id: str) -> tuple[Path, str] | None:
        """Busca video_id en todos los canal.json; devuelve (channel_dir, video_slug) o None."""
        raise NotImplementedError
