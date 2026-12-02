"""Rutas, escritura atómica y registro de slugs en output/.

Diseño:
output/<canal-slug>/<video-slug>.md                 Markdown visible
output/<canal-slug>/_indice.md                      índice (fase 2)
output/<canal-slug>/.algrano/canal.json
    {"channel_id", "name", "slug", "videos": {video_id: video_slug}}
output/.algrano/taxonomy.json                       taxonomía global de categorías
output/<canal-slug>/.algrano/<video-slug>/labels.json  categoría y etiquetas del vídeo
output/<canal-slug>/.algrano/catalog.json           catálogo (fase 2)
output/<canal-slug>/.algrano/<video-slug>/video.json  VideoMeta.to_dict() + {"slug": ...}
output/<canal-slug>/.algrano/<video-slug>/<lang>-<origin>/subtitles.json3
                                                    .../transcript.json  Transcript.to_dict()
                                                    .../summary.json     Summary.to_dict()
                                                    .../<video-slug>.md  Markdown de esa pista
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

from algrano.models import Track, VideoMeta
from algrano.slugs import assign_slug, slugify

RESERVED_VIDEO_SLUGS = frozenset({"_indice"})


def write_atomic(path: Path, data: str | bytes) -> None:
    """Crea directorios padre, escribe a un temporal en el mismo directorio, fsync y os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = data.encode("utf-8") if isinstance(data, str) else data
    tmp = tempfile.NamedTemporaryFile(
        dir=path.parent, delete=False, prefix=f".{path.name}.", suffix=".tmp"
    )
    try:
        with tmp:
            tmp.write(payload)
            tmp.flush()
            os.fsync(tmp.fileno())
        os.replace(tmp.name, path)
    except BaseException:
        Path(tmp.name).unlink(missing_ok=True)
        raise


def write_json(path: Path, data: object) -> None:
    """JSON UTF-8 indentado (ensure_ascii=False) vía write_atomic."""
    write_atomic(path, json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def read_json(path: Path) -> object | None:
    """None si no existe."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return None
    return json.loads(text)


def channel_meta_path(channel_dir: Path) -> Path:
    return channel_dir / ".algrano" / "canal.json"


def catalog_path(channel_dir: Path) -> Path:
    return channel_dir / ".algrano" / "catalog.json"


def index_path(channel_dir: Path) -> Path:
    return channel_dir / "_indice.md"


def labels_path(video_dir: Path) -> Path:
    return video_dir / "labels.json"


def taxonomy_path(root: Path) -> Path:
    return root / ".algrano" / "taxonomy.json"


def subtitles_path(track_dir: Path) -> Path:
    return track_dir / "subtitles.json3"


def transcript_path(track_dir: Path) -> Path:
    return track_dir / "transcript.json"


def summary_json_path(track_dir: Path) -> Path:
    return track_dir / "summary.json"


def track_markdown_path(track_dir: Path, video_slug: str) -> Path:
    return track_dir / f"{video_slug}.md"


class Store:
    def __init__(self, root: Path) -> None:
        self.root = root

    def channels(self) -> list[tuple[Path, dict]]:
        """(carpeta, canal.json) de cada canal registrado en root."""
        if not self.root.is_dir():
            return []
        found = []
        for child in sorted(self.root.iterdir()):
            if child.name.startswith("."):  # p. ej. output/.algrano (taxonomía global)
                continue
            meta = read_json(channel_meta_path(child)) if child.is_dir() else None
            if isinstance(meta, dict):
                found.append((child, meta))
        return found

    def channel_dir(self, channel_id: str, channel_name: str) -> Path:
        """Busca en root/*/.algrano/canal.json un canal con ese channel_id y reutiliza su carpeta
        (aunque el nombre haya cambiado). Si no existe, asigna slugify(name, 'canal') evitando
        colisiones con carpetas existentes en root, crea canal.json y devuelve la carpeta."""
        channels = self.channels()
        for directory, meta in channels:
            if meta.get("channel_id") == channel_id:
                if meta.get("name") != channel_name:
                    meta["name"] = channel_name
                    write_json(channel_meta_path(directory), meta)
                return directory

        taken = {d.name for d in self.root.iterdir() if d.is_dir()} if self.root.is_dir() else set()
        taken.update(str(meta.get("slug")) for _, meta in channels)
        slug = assign_slug(slugify(channel_name, "canal"), taken)
        directory = self.root / slug
        write_json(
            channel_meta_path(directory),
            {"channel_id": channel_id, "name": channel_name, "slug": slug, "videos": {}},
        )
        return directory

    def video_slug(self, channel_dir: Path, video_id: str, title: str) -> str:
        """Reutiliza el slug registrado en canal.json['videos'] para video_id; si no hay,
        asigna slugify(title, 'video') evitando los slugs ya registrados,
        lo guarda y lo devuelve."""
        path = channel_meta_path(channel_dir)
        meta = read_json(path)
        if not isinstance(meta, dict):
            raise FileNotFoundError(f"canal.json no encontrado en {channel_dir}")
        videos: dict[str, str] = meta.setdefault("videos", {})
        if video_id in videos:
            return videos[video_id]
        slug = assign_slug(slugify(title, "video"), set(videos.values()) | RESERVED_VIDEO_SLUGS)
        videos[video_id] = slug
        write_json(path, meta)
        return slug

    def video_dir(self, channel_dir: Path, video_slug: str) -> Path:
        """channel_dir/.algrano/<video_slug>"""
        return channel_dir / ".algrano" / video_slug

    def track_dir(self, channel_dir: Path, video_slug: str, track: Track) -> Path:
        """video_dir/<track.key>"""
        return self.video_dir(channel_dir, video_slug) / track.key

    def visible_summary_path(self, channel_dir: Path, video_slug: str) -> Path:
        """channel_dir/<video_slug>.md"""
        return channel_dir / f"{video_slug}.md"

    def save_video_meta(self, channel_dir: Path, video_slug: str, meta: VideoMeta) -> None:
        """Escribe video.json."""
        data = {**meta.to_dict(), "slug": video_slug}
        write_json(self.video_dir(channel_dir, video_slug) / "video.json", data)

    def summary_tracks(self, channel_dir: Path, video_slug: str) -> list[tuple[str, float]]:
        """(clave de pista, mtime del summary.json) de cada pista con resumen, la más reciente
        primero."""
        vdir = self.video_dir(channel_dir, video_slug)
        if not vdir.is_dir():
            return []
        found = []
        for child in vdir.iterdir():
            path = summary_json_path(child)
            if child.is_dir() and path.is_file():
                found.append((child.name, path.stat().st_mtime))
        found.sort(key=lambda t: (-t[1], t[0]))
        return found

    def find_video(self, video_id: str) -> tuple[Path, str] | None:
        """Busca video_id en todos los canal.json; devuelve (channel_dir, video_slug) o None."""
        for directory, meta in self.channels():
            slug = (meta.get("videos") or {}).get(video_id)
            if slug:
                return directory, slug
        return None
