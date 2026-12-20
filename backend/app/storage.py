"""Emplacement des fichiers sur le disque.

/data/storage/folders/<id>/source/<fichier original>
                          /clips/clip_001.mp4 …
                          /thumbs/clip_001.jpg …
                          /cover.jpg, /watermark.png
"""
import re
import shutil
import unicodedata
from pathlib import Path

from app.config import get_settings


def root() -> Path:
    p = Path(get_settings().storage_dir)
    p.mkdir(parents=True, exist_ok=True)
    return p


def folder_dir(folder_id: int) -> Path:
    return root() / "folders" / str(folder_id)


def source_dir(folder_id: int) -> Path:
    return folder_dir(folder_id) / "source"


def clips_dir(folder_id: int) -> Path:
    return folder_dir(folder_id) / "clips"


def thumbs_dir(folder_id: int) -> Path:
    return folder_dir(folder_id) / "thumbs"


def safe_filename(name: str, default: str = "video.mp4") -> str:
    name = unicodedata.normalize("NFKD", Path(name or "").name).encode("ascii", "ignore").decode()
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", name).strip("._")
    return name[:150] or default


def relative(path: Path) -> str:
    return str(path.relative_to(root()))


def absolute(rel: str) -> Path:
    p = (root() / rel).resolve()
    if root().resolve() not in p.parents:
        raise ValueError("chemin interdit")
    return p


def remove_folder_files(folder_id: int) -> None:
    shutil.rmtree(folder_dir(folder_id), ignore_errors=True)


def disk_free_bytes() -> int:
    return shutil.disk_usage(root()).free
