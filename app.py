"""ThreadSift: a cleaner local viewer for 4chan threads.

Run:  python app.py   then open http://127.0.0.1:5000
"""

import html
import io
import secrets
import time

import requests
from flask import (Flask, abort, flash, redirect, render_template, request,
                   send_file, url_for)

import fetcher
import filters
import images
import storage
from cleaner import parse, title_of, to_text

app = Flask(__name__)
app.secret_key = secrets.token_hex(32)
TOKEN = secrets.token_hex(16)   # stops other websites submitting our forms

SORTS = {
    "active": lambda t: t.get("last_modified", 0),
    "new": lambda t: t.get("time", 0),
    "replies": lambda t: t.get("replies", 0),
}


@app.before_request
def guard():
    if request.host.split(":")[0] not in ("127.0.0.1", "localhost"):
        abort(403)
    if request.method == "POST" and request.form.get("token") != TOKEN:
        abort(403, "This page is out of date. Reload it and try again.")


@app.context_processor
def shared():
    return {"settings": storage.load_settings(), "token": TOKEN}


@app.template_filter("age")
def age(timestamp):
    seconds = max(0, int(time.time() - timestamp))
    if seconds < 3600:
        return f"{seconds // 60}m ago"
    if seconds < 86400:
        return f"{seconds // 3600}h ago"
    return f"{seconds // 86400}d ago"


@app.errorhandler(fetcher.FetchError)
def fetch_failed(error):
    status = 404 if isinstance(error, fetcher.NotFound) else 502
    return render_template("error.html", message=str(error)), status


def check_board(board):
    if not fetcher.valid_board(board):
        abort(404)


def back(default):
    """Return to the page a form came from, only if it is one of ours."""
    target = request.form.get("back", "")
    safe = target.startswith("/") and not target.startswith(("//", "/\\"))
    return redirect(target if safe else default)


@app.get("/")
def home():
    followed = storage.load_settings()["boards"]
    if followed:
        return redirect(url_for("catalogue", board=followed[0]))
    return redirect(url_for("boards"))


@app.route("/boards", methods=["GET", "POST"])
def boards():
    if request.method == "POST":
        chosen = sorted(b for b in request.form.getlist("board") if fetcher.valid_board(b))
        storage.update_settings(lambda s: s.update(boards=chosen))
        flash("Boards updated.")
        return redirect(url_for("home"))
    return render_template("boards.html", all_boards=fetcher.boards())


@app.get("/<board>/")
def catalogue(board):
    check_board(board)
    settings = storage.load_settings()
    query = request.args.get("q", "").strip()
    sort = request.args.get("sort", "replies")
    recent = request.args.get("recent") == "1"

    everything = fetcher.catalog(board)
    threads = filters.visible(everything, board, settings["blocked"], settings["hidden"])
    removed = len(everything) - len(threads)
    if recent:
        cutoff = time.time() - 86400
        threads = [t for t in threads if t.get("last_modified", t.get("time", 0)) >= cutoff]

    cards = []
    for thread in sorted(threads, key=SORTS.get(sort, SORTS["replies"]), reverse=True):
        title = title_of(thread)
        text = to_text(thread.get("com", ""))
        if query and query.lower() not in f"{html.unescape(thread.get('sub', ''))}\n{text}".lower():
            continue
        cards.append({"post": thread, "title": title, "text": text[:280]})

    return render_template("catalogue.html", board=board, cards=cards, removed=removed,
                           q=query, sort=sort, recent=recent)


@app.get("/<board>/thread/<int:number>")
def thread(board, number):
    check_board(board)
    return show_thread(board, number, fetcher.thread(board, number))


def show_thread(board, number, raw_posts, saved=None):
    """Render live posts, or a saved snapshot when saved is given."""
    posts, replies = [], {}
    for raw in raw_posts:
        lines, quotes = parse(raw.get("com", ""))
        posts.append({"raw": raw, "lines": lines})
        for quoted in quotes:
            replies.setdefault(quoted, []).append(raw["no"])
    return render_template("thread.html", board=board, number=number, posts=posts,
                           replies=replies, title=title_of(raw_posts[0]), saved=saved)


def check_image(board, ext=".jpg"):
    check_board(board)
    if ext not in images.EXTENSIONS:
        abort(404)


@app.get("/thumb/<board>/<int:tim>")
def thumb(board, tim):
    check_image(board)
    try:
        return send_file(images.thumbnail(board, tim), max_age=86400)
    except requests.RequestException:
        abort(404)


@app.get("/download/<board>/<int:tim><ext>")
def download(board, tim, ext):
    """The original file, at full resolution, under the poster's filename."""
    check_image(board, ext)
    try:
        data = images.fetch(board, f"{tim}{ext}")
    except requests.RequestException:
        message = "That file is no longer available. It may have been deleted."
        return render_template("error.html", message=message), 404
    name = request.args.get("name") or str(tim)
    return send_file(io.BytesIO(data), as_attachment=True, download_name=name + ext)


@app.post("/<board>/thread/<int:number>/save")
def save(board, number):
    check_board(board)
    target = url_for("thread", board=board, number=number)
    selected = None
    if request.form.get("what") == "selected":
        selected = {int(n) for n in request.form.getlist("post") if n.isdigit()}
        if not selected:
            flash("Tick at least one comment first.")
            return redirect(target)
    try:
        path = storage.save_thread(board, fetcher.thread(board, number), selected,
                                   request.form.get("note", ""), request.form.get("tags", ""))
    except ValueError as error:
        flash(str(error))
    else:
        failed = storage.save_thumbnails(board, path)
        flash(f"Saved to saved/{board}/{path.name}")
        if failed:
            flash(f"{failed} thumbnails could not be downloaded.")
    return redirect(target)


@app.post("/<board>/hide/<int:number>")
def hide(board, number):
    check_board(board)

    def change(settings):
        numbers = settings["hidden"].setdefault(board, [])
        if number not in numbers:
            numbers.append(number)

    storage.update_settings(change)
    return back(url_for("catalogue", board=board))


@app.route("/filters", methods=["GET", "POST"])
def filter_settings():
    if request.method == "POST":
        words = [w.strip() for w in request.form.get("blocked", "").splitlines() if w.strip()]
        show_images = request.form.get("images") == "on"
        unhide = request.form.get("unhide") == "on"

        def change(settings):
            settings.update(blocked=words, images=show_images)
            if unhide:
                settings["hidden"] = {}

        storage.update_settings(change)
        flash("Settings saved.")
        return redirect(url_for("filter_settings"))
    hidden = storage.load_settings()["hidden"]
    thumbs, megabytes = images.cache_size()
    return render_template("filters.html", hidden_count=sum(map(len, hidden.values())),
                           thumbs=thumbs, megabytes=megabytes)


@app.post("/clear-thumbnails")
def clear_thumbnails():
    images.clear_cache()
    flash("Cached thumbnails deleted. Saved threads keep theirs.")
    return redirect(url_for("filter_settings"))


@app.get("/saved")
def saved():
    query = request.args.get("q", "").strip()
    return render_template("saved.html", items=storage.list_saved(query), q=query)


@app.get("/saved/<path:name>")
def saved_file(name):
    text = storage.read_saved(name)
    if text is None:
        abort(404)
    snapshot = None if request.args.get("plain") else storage.read_snapshot(name)
    if snapshot:
        return show_thread(snapshot["board"], snapshot["number"], snapshot["posts"],
                           saved={"name": name, **snapshot})
    return render_template("saved_file.html", name=name, text=text)


@app.post("/delete-saved/<path:name>")
def delete_saved(name):
    if not storage.delete_saved(name):
        abort(404)
    flash("Saved thread deleted.")
    return redirect(url_for("saved"))


@app.get("/saved-thumb/<int:tim>/<path:name>")
def saved_thumb(tim, name):
    path = storage.saved_thumbnail(name, tim)
    if not path:
        abort(404)
    return send_file(path)


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
