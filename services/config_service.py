"""Saved selection file plus the working selection shared by the UI."""
import json
import os
import threading
from datetime import datetime, timezone
from pathlib import Path

from services.storage import atomic_write_json

SCHEMA_VERSION = 1


class SelectionStore:
    """Selected application keys, stored as internal catalogue keys (no WPFInstall prefix)."""

    def __init__(self, path):
        self.path = Path(path)
        self._lock = threading.Lock()
        self._warnings = []
        self.selected = set()
        self.winutil_version = None
        self.dirty = False
        self._load()

    def _load(self):
        if not self.path.exists():
            return
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
            apps = data.get("selected_apps") if isinstance(data, dict) else None
            if not isinstance(apps, list) or not all(isinstance(key, str) for key in apps):
                raise ValueError("selected_apps must be a list of strings")
            version = data.get("winutil_version")
            self.selected = set(apps)
            self.winutil_version = version if isinstance(version, str) else None
        except (OSError, ValueError) as exc:
            self._set_aside_corrupt(exc)

    def _set_aside_corrupt(self, exc):
        backup = self.path.with_name(f"{self.path.stem}.corrupt-{datetime.now():%Y%m%d-%H%M%S}.json")
        try:
            os.replace(self.path, backup)
            moved = f" It was moved to {backup.name}."
        except OSError:
            moved = ""
        self._warnings.append(f"The saved config could not be read ({exc}).{moved} Starting with an empty selection.")

    def take_warnings(self):
        with self._lock:
            warnings, self._warnings = self._warnings, []
            return warnings

    def snapshot(self):
        with self._lock:
            return set(self.selected), self.winutil_version

    def set_keys(self, keys, selected):
        with self._lock:
            before = set(self.selected)
            if selected:
                self.selected.update(keys)
            else:
                self.selected.difference_update(keys)
            self.dirty = self.dirty or self.selected != before

    def replace(self, keys):
        with self._lock:
            new_selection = set(keys)
            self.dirty = self.dirty or new_selection != self.selected
            self.selected = new_selection

    def set_version(self, tag):
        with self._lock:
            if tag != self.winutil_version:
                if self.winutil_version is not None:
                    self.dirty = True
                self.winutil_version = tag

    def save(self):
        with self._lock:
            data = {
                "schema_version": SCHEMA_VERSION,
                "winutil_version": self.winutil_version,
                "saved_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "selected_apps": sorted(self.selected),
            }
        atomic_write_json(self.path, data)
        with self._lock:
            self.dirty = False
        return data
