"""Settings (settings.json) and saved threads (plain text files)."""

import json
import re
import shutil
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

import requests

import images
from cleaner import parse, title_of, to_text

ROOT = Path(__file__).resolve().parent
SETTINGS_FILE = ROOT / "settings.json"
SAVED_DIR = ROOT / "saved"

DEFAULTS = {"boards": ["v"], "blocked": [], "hidden": {}, "images": True}
_lock = threading.Lock()


def load_settings():
    settings = json.loads(json.dumps(DEFAULTS))
    if SETTINGS_FILE.exists():
        settings.update(json.loads(SETTINGS_FILE.read_text(encoding="utf-8")))
    return settings


def update_settings(change):
    """Apply change(settings) and write the file."""
    with _lock:
        settings = load_settings()
        change(settings)
        temporary = SETTINGS_FILE.with_suffix(".tmp")
        temporary.write_text(json.dumps(settings, indent=2), encoding="utf-8")
        temporary.replace(SETTINGS_FILE)


def _one_line(text):
    return " ".join(text.split())


def _when(timestamp):
    return datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M")


def save_thread(board, posts, selected=None, note="", tags=""):
    """Write the whole thread, or only the selected posts. Returns the file path."""
    opening = posts[0]
    number = opening["no"]
    chosen = posts if selected is None else [p for p in posts if p["no"] in selected]
    if not chosen:
        raise ValueError("None of the selected posts are in this thread.")

    title = _one_line(title_of(opening))
    lines = [
        f"Title: {title}",
        f"Board: /{board}/",
        f"Source: https://boards.4chan.org/{board}/thread/{number}",
        f"Saved: {datetime.now():%Y-%m-%d %H:%M}",
        f"Contents: {'whole thread' if selected is None else 'selected posts'} ({len(chosen)})",
        f"Tags: {_one_line(tags)}",
        f"Note: {_one_line(note)}",
    ]
    for post in chosen:
        _, quotes = parse(post.get("com", ""))
        header = f"--- No.{post['no']} | {_when(post['time'])}"
        if quotes:
            header += " | replies to " + ", ".join(f">>{q}" for q in quotes)
        lines += ["", header]
        if post.get("filename"):
            lines.append(f"[file: {post['filename']}{post.get('ext', '')}]")
        lines.append(to_text(post.get("com", "")))

    slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40] or "thread"
    folder = SAVED_DIR / board
    folder.mkdir(parents=True, exist_ok=True)
    stem = f"{datetime.now():%Y-%m-%d}_{number}_{slug}"
    path, copy = folder / f"{stem}.txt", 1
    while True:
        try:
            with path.open("x", encoding="utf-8") as handle:
                handle.write("\n".join(lines) + "\n")
            break
        except FileExistsError:
            copy += 1
            path = folder / f"{stem}-{copy}.txt"

    # A copy of the posts, so the save can be shown as a thread again
    snapshot = {"board": board, "number": number, "tags": _one_line(tags),
                "note": _one_line(note), "whole": selected is None, "posts": chosen}
    path.with_suffix(".json").write_text(json.dumps(snapshot), encoding="utf-8")
    return path


def _files_folder(text_path):
    return text_path.with_name(text_path.stem + "_files")


def save_thumbnails(board, text_path):
    """Keep thumbnails next to a save. Returns how many could not be fetched."""
    snapshot = json.loads(text_path.with_suffix(".json").read_text(encoding="utf-8"))
    tims = [p["tim"] for p in snapshot["posts"] if p.get("tim") and not p.get("filedeleted")]
    folder = _files_folder(text_path)

    def keep(tim):
        try:
            source = images.thumbnail(board, tim)
            folder.mkdir(exist_ok=True)
            shutil.copyfile(source, folder / source.name)
            return 0
        except (requests.RequestException, OSError):
            return 1

    with ThreadPoolExecutor(max_workers=4) as pool:
        return sum(pool.map(keep, tims))


def _inside_saved(name):
    path = (SAVED_DIR / name).resolve()
    if not path.is_relative_to(SAVED_DIR.resolve()) or path.suffix != ".txt" or not path.is_file():
        return None
    return path


def read_snapshot(name):
    """The posts of a save, or None for saves made before snapshots existed."""
    path = _inside_saved(name)
    if not path or not path.with_suffix(".json").is_file():
        return None
    return json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))


def delete_saved(name):
    """Permanently remove one save: text, snapshot and thumbnails."""
    path = _inside_saved(name)
    if not path:
        return False
    shutil.rmtree(_files_folder(path), ignore_errors=True)
    path.with_suffix(".json").unlink(missing_ok=True)
    path.unlink()
    return True


def saved_thumbnail(name, tim):
    path = _inside_saved(name)
    if not path:
        return None
    thumb = _files_folder(path) / f"{int(tim)}s.jpg"
    return thumb if thumb.is_file() else None


def list_saved(query=""):
    """Saved files, newest first, optionally only those containing query."""
    results = []
    files = sorted(SAVED_DIR.glob("*/*.txt"), key=lambda p: p.stat().st_mtime, reverse=True)
    for path in files:
        text = path.read_text(encoding="utf-8")
        if query and query.lower() not in text.lower():
            continue
        fields = {}
        for line in text.splitlines()[:7]:
            key, _, value = line.partition(": ")
            fields[key.rstrip(":").lower()] = value
        results.append({"name": f"{path.parent.name}/{path.name}", **fields})
    return results


def read_saved(name):
    path = _inside_saved(name)
    return path.read_text(encoding="utf-8") if path else None
