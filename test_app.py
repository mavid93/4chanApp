"""Run with:  python -m unittest -v   (no network needed)"""

import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

import app as web
import cleaner
import fetcher
import filters
import images
import storage

NOW = int(time.time())
OPENING = {"no": 100, "sub": "Good &amp; useful", "com": "first<br><script>alert(1)</script>",
           "time": NOW, "last_modified": NOW, "replies": 1}
REPLY = {"no": 101, "time": NOW,
         "com": '<a href="#p100" class="quotelink">&gt;&gt;100</a><br><span class="quote">&gt;yes</span> long<wbr>word'}


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for patch in (
            mock.patch.object(storage, "SETTINGS_FILE", Path(folder.name) / "settings.json"),
            mock.patch.object(storage, "SAVED_DIR", Path(folder.name) / "saved"),
            mock.patch.object(fetcher, "catalog", return_value=[OPENING]),
            mock.patch.object(fetcher, "thread", return_value=[OPENING, REPLY]),
            mock.patch.object(images, "CACHE_DIR", Path(folder.name) / "cache"),
            mock.patch.object(images, "fetch", return_value=b"picture"),
        ):
            patch.start()
            self.addCleanup(patch.stop)
        self.client = web.app.test_client()

    def post(self, url, **data):
        return self.client.post(url, data={"token": web.TOKEN, **data}, follow_redirects=True)


class Logic(Base):
    def test_cleaner(self):
        lines, quotes = cleaner.parse(REPLY["com"])
        self.assertEqual(quotes, [100])
        self.assertEqual(cleaner.to_text(REPLY["com"]), ">>100\n>yes longword")
        self.assertEqual(lines[1][0]["kind"], "quote")
        self.assertEqual(cleaner.title_of(OPENING), "Good & useful")

    def test_filters_match_whole_words(self):
        self.assertTrue(filters.is_blocked(OPENING, ["useful"]))
        self.assertFalse(filters.is_blocked(OPENING, ["use"]))
        self.assertEqual(filters.visible([OPENING], "v", [], {"v": [100]}), [])

    def test_save_selected_and_search(self):
        path = storage.save_thread("v", [OPENING, REPLY], {101}, "keep\nthis", "tips")
        text = path.read_text(encoding="utf-8")
        self.assertIn("replies to >>100", text)
        self.assertIn("Note: keep this", text)
        self.assertNotIn("No.100 |", text)
        self.assertEqual(len(storage.list_saved("longword")), 1)
        second = storage.save_thread("v", [OPENING, REPLY], {101})
        self.assertNotEqual(path, second)

    def test_read_saved_stays_in_folder(self):
        storage.save_thread("v", [OPENING])
        self.assertIsNone(storage.read_saved("../settings.json"))


class Pages(Base):
    def test_pages_load_without_raw_post_html(self):
        for url in ("/v/", "/v/thread/100", "/filters", "/saved"):
            response = self.client.get(url)
            self.assertEqual(response.status_code, 200, url)
            self.assertNotIn(b"<script>alert", response.data)

    def test_hide_and_block(self):
        self.post("/v/hide/100")
        self.assertIn(b"1 filtered out", self.client.get("/v/").data)
        self.post("/filters", blocked="useful", unhide="on")
        self.assertIn(b"1 filtered out", self.client.get("/v/").data)

    def test_save_from_page(self):
        self.assertIn(b"Tick at least one", self.post("/v/thread/100/save", what="selected").data)
        self.assertIn(b"Saved to saved/v/", self.post("/v/thread/100/save", what="all").data)

    def test_saved_thread_keeps_thumbnails_after_cache_is_cleared(self):
        with_file = {**OPENING, "tim": 555, "ext": ".png", "filename": "cat"}
        fetcher.thread.return_value = [with_file, REPLY]
        self.post("/v/thread/100/save", what="all")
        self.post("/clear-thumbnails")
        self.assertEqual(images.cache_size()[0], 0)

        name = storage.list_saved()[0]["name"]
        page = self.client.get(f"/saved/{name}")
        self.assertIn(b"Saved copy", page.data)
        self.assertIn(b"Download original", page.data)
        self.assertNotIn(b"savebar", page.data)
        self.assertEqual(self.client.get(f"/saved-thumb/555/{name}").data, b"picture")

    def test_delete_saved_thread(self):
        fetcher.thread.return_value = [{**OPENING, "tim": 555, "ext": ".png"}, REPLY]
        self.post("/v/thread/100/save", what="all")
        name = storage.list_saved()[0]["name"]
        self.assertEqual(self.client.post(f"/delete-saved/{name}").status_code, 403)
        self.assertFalse(storage.delete_saved("../settings.json"))
        self.assertIn(b"Saved thread deleted", self.post(f"/delete-saved/{name}").data)
        self.assertEqual(list((storage.SAVED_DIR / "v").iterdir()), [])

    def test_download_uses_original_name(self):
        response = self.client.get("/download/v/555.png?name=cat")
        self.assertIn("filename=cat.png", response.headers["Content-Disposition"])
        self.assertEqual(response.data, b"picture")
        self.assertEqual(self.client.get("/download/v/555.exe").status_code, 404)

    def test_forms_need_token(self):
        self.assertEqual(self.client.post("/v/hide/100").status_code, 403)
        self.assertEqual(self.client.get("/v/", headers={"Host": "evil.example"}).status_code, 403)


if __name__ == "__main__":
    unittest.main()
