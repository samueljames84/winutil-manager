"""Loads and normalises the WinUtil application catalogue for one release."""
import json

import requests

from services.github_service import REPO, TIMEOUT_SECONDS
from services.storage import atomic_write_json

RAW_URL = "https://raw.githubusercontent.com/{repo}/{tag}/config/applications.json"
KEY_PREFIX = "WPFInstall"


class CatalogueError(Exception):
    pass


def internal_key(raw_key):
    """Strip the WPFInstall prefix used by older catalogues and by selection keys."""
    if raw_key.startswith(KEY_PREFIX) and len(raw_key) > len(KEY_PREFIX):
        return raw_key[len(KEY_PREFIX):]
    return raw_key


def selection_key(key):
    return KEY_PREFIX + key


def _text(value):
    if value is None:
        return None
    text = str(value).strip()
    return None if text in ("", "na", "NA") else text


def parse_catalogue(raw):
    """Return {internal_key: app} for a parsed applications.json object."""
    if not isinstance(raw, dict) or not raw:
        raise CatalogueError("applications.json is empty or not a JSON object.")
    apps = {}
    for raw_key, entry in raw.items():
        if not isinstance(entry, dict):
            raise CatalogueError(f"Catalogue entry '{raw_key}' is not an object.")
        key = internal_key(raw_key)
        if key in apps:
            raise CatalogueError(f"Duplicate application key '{key}'.")
        apps[key] = {
            "key": key,
            "selection_key": selection_key(key),
            "name": _text(entry.get("content")) or key,
            "category": _text(entry.get("category")) or "Uncategorized",
            "description": _text(entry.get("description")) or "",
            "link": _text(entry.get("link")),
            "winget": _text(entry.get("winget")),
            "choco": _text(entry.get("choco")),
            "foss": entry.get("foss") is True,
        }
    return apps


def load_catalogue(tag, cache_dir):
    """Return (apps, info). Uses live data when it parses, otherwise the cached copy."""
    cache_file = cache_dir / f"{tag}.json"
    url = RAW_URL.format(repo=REPO, tag=tag)
    try:
        response = requests.get(url, timeout=TIMEOUT_SECONDS)
        response.raise_for_status()
        raw = response.json()
        apps = parse_catalogue(raw)
    except (requests.RequestException, ValueError, CatalogueError) as exc:
        try:
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            raise CatalogueError(f"Could not load the catalogue for {tag} and no cache exists: {exc}") from exc
        return parse_catalogue(cached), {"source": "cache", "error": str(exc)}
    atomic_write_json(cache_file, raw)
    return apps, {"source": "live", "error": None}


def diff_catalogues(old, new):
    old_keys, new_keys = set(old), set(new)
    return {
        "added": sorted(new_keys - old_keys),
        "removed": sorted(old_keys - new_keys),
        "unchanged": len(old_keys & new_keys),
    }
