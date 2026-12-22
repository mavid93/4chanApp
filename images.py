"""Pictures: a thumbnail cache you can clear, and downloads of originals."""

import shutil
import threading
from pathlib import Path

import requests

IMAGE_HOST = "https://i.4cdn.org"
CACHE_DIR = Path(__file__).resolve().parent / "cache" / "thumbs"
EXTENSIONS = (".jpg", ".png", ".gif", ".webm", ".pdf", ".swf", ".mp4")

_downloads = threading.Semaphore(4)   # be gentle with the image server


def fetch(board, filename):
    """The bytes of one file from the image server."""
    with _downloads:
        response = requests.get(f"{IMAGE_HOST}/{board}/{filename}", timeout=60)
    response.raise_for_status()
    return response.content


def thumbnail(board, tim):
    """Path to a cached thumbnail, downloading it the first time."""
    path = CACHE_DIR / board / f"{int(tim)}s.jpg"
    if not path.exists():
        data = fetch(board, path.name)
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_suffix(f".{threading.get_ident()}.tmp")
        temporary.write_bytes(data)
        temporary.replace(path)
    return path


def cache_size():
    """(number of thumbnails, size in MB)."""
    files = list(CACHE_DIR.glob("*/*.jpg"))
    return len(files), sum(f.stat().st_size for f in files) / 1_000_000


def clear_cache():
    """Deletes cached thumbnails only; saved threads keep their own copies."""
    shutil.rmtree(CACHE_DIR, ignore_errors=True)
