import shutil
import tempfile
import unittest
from pathlib import Path

from services import icon_service

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


class IconServiceTests(unittest.TestCase):
    def test_candidates_prefer_touch_icon_and_resolve_relative_urls(self):
        page = (
            '<link rel="stylesheet" href="/site.css">'
            '<link rel="icon" href="img/favicon-32.png">'
            '<link rel="apple-touch-icon" href="/touch.png">'
            '<link rel="mask-icon" href="/mask.svg">'
        )
        self.assertEqual(
            icon_service.icon_candidates(page, "https://example.com/"),
            ["https://example.com/touch.png", "https://example.com/img/favicon-32.png"],
        )

    def test_sniff_accepts_raster_and_rejects_html_or_svg(self):
        self.assertEqual(icon_service.sniff_extension(PNG), ".png")
        self.assertIsNone(icon_service.sniff_extension(b"<!doctype html><html>"))
        self.assertIsNone(icon_service.sniff_extension(b"<svg xmlns='http://www.w3.org/2000/svg'>"))

    def test_recent_miss_is_not_refetched(self):
        cache = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, cache, True)
        calls = []

        def no_icon(url, limit):
            calls.append(url)
            return None

        self.assertIsNone(icon_service.fetch_icon("https://example.org/app", cache, now=1000, get=no_icon))
        first_round = len(calls)
        self.assertIsNone(icon_service.fetch_icon("https://example.org/other", cache, now=2000, get=no_icon))
        self.assertEqual(len(calls), first_round)


if __name__ == "__main__":
    unittest.main()
