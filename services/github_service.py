"""Stable WinUtil release list from the GitHub API, with a cached fallback."""
import json
import os
import re
from datetime import datetime, timezone

import requests

from services.storage import atomic_write_json

REPO = "ChrisTitusTech/winutil"
RELEASES_URL = f"https://api.github.com/repos/{REPO}/releases"
TIMEOUT_SECONDS = 15
PAGE_SIZE = 100
MAX_PAGES = 10
TAG_PATTERN = re.compile(r"^(\d{2})\.(\d{2})\.(\d{2})$")


class ReleaseError(Exception):
    pass


def parse_tag(tag):
    match = TAG_PATTERN.match(tag or "")
    if not match:
        return None
    return tuple(int(part) for part in match.groups())


def _headers():
    headers = {"Accept": "application/vnd.github+json", "User-Agent": "winutil-manager"}
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def _fetch_pages():
    releases = []
    for page in range(1, MAX_PAGES + 1):
        response = requests.get(
            RELEASES_URL,
            params={"per_page": PAGE_SIZE, "page": page},
            headers=_headers(),
            timeout=TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        batch = response.json()
        if not isinstance(batch, list):
            raise ReleaseError("GitHub returned an unexpected release payload.")
        releases.extend(batch)
        if len(batch) < PAGE_SIZE:
            break
    return releases


def _stable_only(raw_releases):
    stable = {}
    for item in raw_releases:
        tag = item.get("tag_name")
        if item.get("draft") or item.get("prerelease") or parse_tag(tag) is None:
            continue
        stable.setdefault(tag, {
            "tag": tag,
            "name": item.get("name") or tag,
            "published_at": item.get("published_at"),
            "url": item.get("html_url"),
        })
    return sorted(stable.values(), key=lambda release: parse_tag(release["tag"]), reverse=True)


def _read_cache(cache_file):
    try:
        data = json.loads(cache_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or not isinstance(data.get("releases"), list):
        return None
    return data


def fetch_stable_releases(cache_file):
    """Return (releases, info). Uses the cached list when GitHub cannot be reached."""
    try:
        releases = _stable_only(_fetch_pages())
        if not releases:
            raise ReleaseError("GitHub returned no stable WinUtil releases.")
        fetched_at = datetime.now(timezone.utc).isoformat(timespec="seconds")
        atomic_write_json(cache_file, {"fetched_at": fetched_at, "releases": releases})
        return releases, {"source": "live", "fetched_at": fetched_at, "error": None}
    except (requests.RequestException, ValueError, ReleaseError) as exc:
        cached = _read_cache(cache_file)
        if cached is None:
            raise ReleaseError(f"Could not load WinUtil releases and no cache exists: {exc}") from exc
        return cached["releases"], {"source": "cache", "fetched_at": cached.get("fetched_at"), "error": str(exc)}
