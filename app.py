"""WinUtil Application Manager: a local Flask UI for choosing apps from WinUtil stable releases."""
import json
import threading
from functools import wraps
from pathlib import Path

from flask import Flask, abort, jsonify, render_template, request, send_file

from services import icon_service, winutil_format
from services.catalogue_service import CatalogueError, diff_catalogues, load_catalogue
from services.config_service import SelectionStore
from services.github_service import ReleaseError, fetch_stable_releases
from services.storage import atomic_write_json

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
CACHE_DIR = DATA_DIR / "cache"
EXPORT_DIR = DATA_DIR / "exports"
CONFIG_FILE = DATA_DIR / "winutil-config.json"
RELEASES_CACHE = CACHE_DIR / "releases.json"
CATALOGUE_CACHE_DIR = CACHE_DIR / "applications"
ICON_CACHE_DIR = CACHE_DIR / "icons"
HOST = "127.0.0.1"
PORT = 5000

app = Flask(__name__)
store = SelectionStore(CONFIG_FILE)
_lock = threading.RLock()
_releases = {"items": None, "info": None}
_catalogues = {}


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


@app.errorhandler(ApiError)
def _handle_api_error(exc):
    return jsonify({"error": str(exc)}), exc.status


def _service_errors(func):
    @wraps(func)
    def wrapper(*args, **kwargs):
        try:
            return func(*args, **kwargs)
        except (ReleaseError, CatalogueError) as exc:
            raise ApiError(str(exc), 503) from exc
        except OSError as exc:
            raise ApiError(f"File error: {exc}", 500) from exc
    return wrapper


def _releases_state(force=False):
    with _lock:
        if force or _releases["items"] is None:
            items, info = fetch_stable_releases(RELEASES_CACHE)
            _releases["items"], _releases["info"] = items, info
        return _releases["items"], _releases["info"]


def _catalogue(tag, force=False):
    with _lock:
        if force or tag not in _catalogues:
            _catalogues[tag] = load_catalogue(tag, CATALOGUE_CACHE_DIR)
        return _catalogues[tag]


def _resolve_tag(releases):
    """The saved release if it still exists, otherwise the newest stable release."""
    tags = [release["tag"] for release in releases]
    with _lock:
        if store.winutil_version not in tags:
            store.set_version(tags[0])
        return store.winutil_version


def _current(force=False):
    releases, release_info = _releases_state(force=force)
    tag = _resolve_tag(releases)
    apps, catalogue_info = _catalogue(tag, force=force)
    return releases, release_info, tag, apps, catalogue_info


def _launch_command(tag, config_path):
    url = f"https://github.com/ChrisTitusTech/winutil/releases/download/{tag}/winutil.ps1"
    return f"iex \"& {{ $(irm '{url}') }} -Config '{config_path}'\""


def _build_state(import_report=None):
    releases, release_info, tag, apps, catalogue_info = _current()
    selected, _ = store.snapshot()
    rows = sorted(
        ({**app, "selected": app["key"] in selected} for app in apps.values()),
        key=lambda app: (app["category"].lower(), app["name"].lower()),
    )
    return {
        "releases": releases,
        "release_info": release_info,
        "selected_version": tag,
        "catalogue_info": catalogue_info,
        "export_format": winutil_format.export_format(tag),
        "apps": rows,
        "selected_count": len(selected & set(apps)),
        "selected_outside_release": len(selected - set(apps)),
        "dirty": store.dirty,
        "config_path": str(CONFIG_FILE),
        "warnings": store.take_warnings(),
        "import_report": import_report,
        "launch_command": _launch_command(tag, "<path-to-exported-config.json>"),
    }


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/icon/<key>")
@_service_errors
def app_icon(key):
    _, _, _, apps, _ = _current()
    entry = apps.get(key)
    path = icon_service.fetch_icon(entry["link"], ICON_CACHE_DIR) if entry and entry["link"] else None
    if path is None:
        abort(404)
    return send_file(path, max_age=86400)


@app.post("/api/state")
@_service_errors
def get_state():
    return jsonify(_build_state())


@app.post("/api/version")
@_service_errors
def set_version():
    tag = (request.get_json(silent=True) or {}).get("tag")
    releases, _ = _releases_state()
    if tag not in {release["tag"] for release in releases}:
        raise ApiError("That is not a known stable WinUtil release.")
    store.set_version(tag)
    return jsonify(_build_state())


@app.post("/api/selection")
@_service_errors
def update_selection():
    body = request.get_json(silent=True) or {}
    keys, selected = body.get("keys"), body.get("selected")
    if not isinstance(keys, list) or not all(isinstance(key, str) for key in keys) or not isinstance(selected, bool):
        raise ApiError("Expected {\"keys\": [...], \"selected\": true|false}.")
    _, _, tag, apps, _ = _current()
    unknown = [key for key in keys if key not in apps]
    if unknown:
        raise ApiError(f"Not in WinUtil {tag}: {', '.join(unknown[:5])}")
    store.set_keys(keys, selected)
    return jsonify(_build_state())


@app.post("/api/selection/clear")
@_service_errors
def clear_selection():
    store.replace([])
    return jsonify(_build_state())


@app.post("/api/save")
@_service_errors
def save_config():
    try:
        data = store.save()
    except OSError as exc:
        raise ApiError(f"Could not write the config file: {exc}", 500) from exc
    return jsonify({"saved_at": data["saved_at"], "path": str(CONFIG_FILE), "state": _build_state()})


@app.post("/api/import")
@_service_errors
def import_config():
    content = (request.get_json(silent=True) or {}).get("content")
    if not isinstance(content, str) or not content.strip():
        raise ApiError("Choose a WinUtil JSON file to import.")
    try:
        payload = json.loads(content)
    except ValueError as exc:
        raise ApiError(f"The file is not valid JSON: {exc}") from exc
    _, _, _, apps, _ = _current()
    try:
        result = winutil_format.parse_import(payload, apps)
    except winutil_format.ImportRejected as exc:
        raise ApiError(str(exc)) from exc
    store.replace(result.selected)
    report = {
        "format": result.format,
        "imported": len(result.selected),
        "unknown": result.unknown,
        "unsupported": result.unsupported,
    }
    return jsonify(_build_state(report))


@app.post("/api/export")
@_service_errors
def export_config():
    _, _, tag, apps, _ = _current()
    selected, _ = store.snapshot()
    config = winutil_format.build_export(tag, selected, apps)
    filename = f"winutil-config-{tag}.json"
    path = EXPORT_DIR / filename
    atomic_write_json(path, config)
    return jsonify({
        "filename": filename,
        "path": str(path),
        "config": config,
        "exported_count": len(selected & set(apps)),
        "skipped_count": len(selected - set(apps)),
        "export_format": winutil_format.export_format(tag),
        "launch_command": _launch_command(tag, str(path)),
    })


@app.post("/api/refresh")
@_service_errors
def refresh():
    releases, _ = _releases_state(force=True)
    tag = _resolve_tag(releases)
    with _lock:
        previous = _catalogues.get(tag)
    apps, _ = _catalogue(tag, force=True)
    diff = diff_catalogues(previous[0], apps) if previous else None
    return jsonify({"diff": diff, "state": _build_state()})


if __name__ == "__main__":
    app.run(host=HOST, port=PORT, debug=False)
