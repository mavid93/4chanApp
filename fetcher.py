"""Read-only access to the 4chan JSON API, following its rules."""

import re
import threading
import time

import requests

API = "https://a.4cdn.org"
MIN_GAP = 1.0      # seconds between requests (API rule)
CACHE_FOR = 30     # seconds before a URL is asked for again

_lock = threading.Lock()
_cache = {}        # url -> (checked_at, last_modified_header, data)
_last_request = 0.0


class FetchError(Exception):
    pass


class NotFound(FetchError):
    pass


def valid_board(board):
    return bool(re.fullmatch(r"[a-z0-9]{1,8}", board))


def _get_json(url):
    global _last_request
    with _lock:
        cached = _cache.get(url)
        if cached and time.monotonic() - cached[0] < CACHE_FOR:
            return cached[2]

        wait = MIN_GAP - (time.monotonic() - _last_request)
        if wait > 0:
            time.sleep(wait)

        headers = {}
        if cached and cached[1]:
            headers["If-Modified-Since"] = cached[1]
        try:
            response = requests.get(url, headers=headers, timeout=15)
            _last_request = time.monotonic()
            if response.status_code == 304 and cached:
                _cache[url] = (_last_request, cached[1], cached[2])
                return cached[2]
            if response.status_code == 404:
                raise NotFound("Not found. The thread may have been deleted.")
            response.raise_for_status()
            data = response.json()
        except (requests.RequestException, ValueError) as error:
            _last_request = time.monotonic()
            raise FetchError(f"Could not reach the API: {error}") from error

        _cache[url] = (_last_request, response.headers.get("Last-Modified"), data)
        return data


def boards():
    return _get_json(f"{API}/boards.json")["boards"]


def catalog(board):
    """All live threads on a board, as a flat list."""
    pages = _get_json(f"{API}/{board}/catalog.json")
    return [thread for page in pages for thread in page["threads"]]


def thread(board, number):
    """All posts in a thread; the first one is the opening post."""
    return _get_json(f"{API}/{board}/thread/{number}.json")["posts"]
