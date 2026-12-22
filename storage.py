"""Settings (settings.json) and saved threads (plain text files)."""

import json
import re
import threading
from datetime import datetime
from pathlib import Path

from cleaner import parse, title_of, to_text

ROOT = Path(__file__).resolve().parent
SETTINGS_FILE = ROOT / "settings.json"
SAVED_DIR = ROOT / "saved"

DEFAULTS = {"boards": ["v"], "blocked": [], "hidden": {}, "images": False}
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
            return path
        except FileExistsError:
            copy += 1
            path = folder / f"{stem}-{copy}.txt"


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
    path = (SAVED_DIR / name).resolve()
    if not path.is_relative_to(SAVED_DIR.resolve()) or path.suffix != ".txt" or not path.is_file():
        return None
    return path.read_text(encoding="utf-8")
