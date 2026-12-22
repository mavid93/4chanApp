"""Decides which threads never appear in the catalogue."""

import html
import re

from cleaner import to_text


def is_blocked(post, words):
    """Whole-word, case-insensitive match against subject and comment."""
    text = html.unescape(post.get("sub", "")) + "\n" + to_text(post.get("com", ""))
    return any(
        re.search(rf"(?<!\w){re.escape(word)}(?!\w)", text, re.IGNORECASE)
        for word in words
        if word
    )


def visible(threads, board, words, hidden):
    hidden_here = set(hidden.get(board, []))
    return [
        t for t in threads
        if t["no"] not in hidden_here and not is_blocked(t, words)
    ]
