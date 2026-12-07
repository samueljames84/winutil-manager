"""Fetches an application's website icon, caches it on disk, and remembers misses for a while."""
import html
import os
import re
import time
from pathlib import Path
from urllib.parse import urljoin, urlparse

import requests

from services.github_service import TIMEOUT_SECONDS

USER_AGENT = "Mozilla/5.0 (compatible; winutil-manager icon fetcher)"
MAX_PAGE_BYTES = 512 * 1024
MAX_ICON_BYTES = 256 * 1024
MISS_TTL_SECONDS = 7 * 24 * 3600
MAX_CANDIDATES = 4
CACHE_EXTENSIONS = (".png", ".ico", ".gif", ".jpg", ".webp")

_LINK_TAG = re.compile(r"<link\b[^>]*>", re.IGNORECASE)
_REL_ATTR = re.compile(r"\brel\s*=\s*[\"']([^\"']+)[\"']", re.IGNORECASE)
_HREF_ATTR = re.compile(r"\bhref\s*=\s*[\"']([^\"']+)[\"']", re.IGNORECASE)


def website_base(link):
    """Return scheme://host for an http(s) link, or None."""
    parsed = urlparse(link or "")
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        return None
    return f"{parsed.scheme}://{parsed.netloc}"


def _rank(rel):
    """Lower is better: touch icons are usually the largest image."""
    if "apple-touch-icon" in rel:
        return 0
    if "icon" in rel.split() and "mask-icon" not in rel:
        return 1
    return None


def icon_candidates(page_html, page_url):
    """Icon URLs declared in a page's <link> tags, best first."""
    ranked = []
    for tag in _LINK_TAG.findall(page_html):
        rel_match, href_match = _REL_ATTR.search(tag), _HREF_ATTR.search(tag)
        if not rel_match or not href_match:
            continue
        rank = _rank(rel_match.group(1).lower())
        if rank is not None:
            ranked.append((rank, urljoin(page_url, html.unescape(href_match.group(1)).strip())))
    ranked.sort(key=lambda item: item[0])
    return [url for _, url in ranked]


def sniff_extension(data):
    """Return the file extension for known raster icon formats, else None."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\x00\x00\x01\x00"):
        return ".ico"
    if data.startswith(b"GIF87a") or data.startswith(b"GIF89a"):
        return ".gif"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def _get(url, limit):
    """Body of a successful GET, capped at limit bytes, or None."""
    try:
        with requests.get(url, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS, stream=True) as response:
            if response.status_code != 200:
                return None
            body = bytearray()
            for chunk in response.iter_content(chunk_size=16384):
                body.extend(chunk)
                if len(body) > limit:
                    return None
            return bytes(body)
    except requests.RequestException:
        return None


def _write_atomic(path, data):
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _safe_name(base):
    return re.sub(r"[^a-z0-9.-]", "_", urlparse(base).netloc.lower())


def fetch_icon(link, cache_dir, now=None, get=_get):
    """Return the cached icon path for a website, fetching it when needed. None if there is no icon."""
    base = website_base(link)
    if base is None:
        return None
    now = time.time() if now is None else now
    cache_dir.mkdir(parents=True, exist_ok=True)
    stem = cache_dir / _safe_name(base)
    for ext in CACHE_EXTENSIONS:
        if (stem.with_name(stem.name + ext)).exists():
            return stem.with_name(stem.name + ext)
    miss = stem.with_name(stem.name + ".miss")
    if miss.exists() and now - float(miss.read_text(encoding="utf-8") or 0) < MISS_TTL_SECONDS:
        return None

    page = get(base + "/", MAX_PAGE_BYTES)
    candidates = icon_candidates(page.decode("utf-8", "replace"), base + "/") if page else []
    candidates.append(base + "/favicon.ico")
    for url in candidates[:MAX_CANDIDATES]:
        data = get(url, MAX_ICON_BYTES)
        ext = sniff_extension(data) if data else None
        if ext:
            path = stem.with_name(stem.name + ext)
            _write_atomic(path, data)
            miss.unlink(missing_ok=True)
            return path

    _write_atomic(miss, str(now).encode("utf-8"))
    return None
