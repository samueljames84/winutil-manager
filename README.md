# WinUtil Application Manager

A local web app for choosing applications from the official Chris Titus Tech
[WinUtil](https://github.com/ChrisTitusTech/winutil) stable releases. It lists the
apps for a chosen release, saves your selection, and imports and exports
WinUtil-compatible configuration files.

It runs on your machine only (Flask bound to `127.0.0.1:5000`).

## Requirements

- Python 3.10 or newer
- Internet access to GitHub (for release lists and catalogues). Cached data is used when offline.

## Running

Double-click `start.bat`, or run:

```powershell
python -m pip install -r requirements.txt
python app.py
```

Then open http://127.0.0.1:5000.

## Using it

1. Pick a stable WinUtil release from the dropdown. The newest release is used by default, or the release saved in your config.
2. Tick the applications you want, or use Select shown / Clear shown / Clear all. Tick **Selected only** to show just the chosen apps. The count next to it shows how many are selected and how many are visible.
3. Click **Save selection**. The selection is stored in `data/winutil-config.json`.
4. Click **Export config** to create `data/exports/winutil-config-<tag>.json` and download it. The panel shows a command that runs WinUtil with that file via `-Config`.
5. **Import config** replaces the current selection with the contents of a WinUtil JSON file.
6. **Refresh** re-downloads the release list and the current catalogue, and reports added, removed, and unchanged apps.

Selections survive browser refreshes while the app is running, and they are saved
across restarts once you click Save. Changing release does not clear the selection.
Selected apps that do not exist in the current release are kept but not exported.

The header, search and filter toolbar, and category card stay pinned at the top while you
scroll. The card shows the category you are currently in and updates as you pass each
section. Messages such as "All changes saved" appear in the status bar at the bottom of the
window, which stays visible at all times.

## Icons

Each app's icon is fetched from the app's own website, using the `link` value from the
WinUtil catalogue. The app:

1. Downloads the site's home page and reads its `<link rel="apple-touch-icon">` and
   `<link rel="icon">` tags, largest first.
2. Falls back to `/favicon.ico` on the same site.
3. Tries up to four candidates. Pages are capped at 512 KB and icons at 256 KB. Only PNG, ICO,
   GIF, JPEG and WebP files are accepted, and the format is checked from the file's first bytes.

Icons are cached in `data/cache/icons/` by site, so each site is fetched once. A site that
has no usable icon is remembered for 7 days before it is tried again. Apps without a website,
or whose sites declare no icon, show a letter badge with their initials instead.

The browser's 404 messages for `/api/icon/<key>` in the developer console are expected when
an app has no icon.

## Theme

The look uses a neo-brutalist cream theme (thick black outlines, hard offset shadows and
pill buttons) with a 60/30/10 colour split:
60% dominant (cream page background), 30% secondary (header, panels, cards and inputs) and
10% accent (orange primary buttons, checkmarks and highlights). The complementary yellow is used for
the sticky category card, alternate app icons and success states. Each app row shows its website icon when one is found, otherwise a letter badge with its initials (see [Icons](#icons)).

Click **Theme** to open the colour editor. It drops down under the pinned header. Edit the six colours and changes apply immediately. They are stored in
this browser's local storage. **Export theme JSON** downloads `winutil-theme-<name>.json`:

```json
{
  "name": "Custom",
  "version": 1,
  "split": { "dominant": 60, "secondary": 30, "accent": 10 },
  "colors": {
    "dominant": "#f2e4cc",
    "secondary": "#fff8ec",
    "accent": "#f07a2e",
    "complement": "#f5c542",
    "text": "#111111",
    "muted": "#4d463b"
  }
}
```

**Import theme** accepts the same format. Every colour must be a `#rrggbb` hex value,
otherwise the import is rejected and the current theme is kept. **Reset to default**
restores the cream palette. Themes saved by earlier versions are not reused, because the
storage key changed when the default was replaced.

## Config formats

Releases are split into two export eras, matching WinUtil's own code:

- **Flat array** (26.02.18 and later): `["WPFInstall7zip", "WPFInstallgit"]`
- **Legacy object** (26.02.11 and earlier): `{"Install": [...], "WPFTweaks": [], "WPFFeature": [], "WPFInstall": [...]}`

Import accepts both. Entries for tweaks, toggles, features, and Appx items are
reported as unsupported and not applied. Unknown entries are reported and not applied.
An import that matches no applications for the current release is rejected and the
current selection is kept.

## Data files

| Path | Contents |
| --- | --- |
| `data/winutil-config.json` | Saved selection (`schema_version`, `winutil_version`, `saved_at`, `selected_apps`) |
| `data/cache/releases.json` | Last successful release list |
| `data/cache/applications/<tag>.json` | Last successful catalogue for each release |
| `data/cache/icons/` | Website icons by site, and miss markers for sites without one |
| `data/exports/` | Exported config files |

A corrupt saved config is moved aside to `winutil-config.corrupt-<time>.json` and an empty selection is used.

The GitHub API allows 60 unauthenticated requests per hour. Set `GITHUB_TOKEN` to raise that limit.

## Compatibility notes

- The `-Config` launch flag was confirmed in the source of releases 24.06.11, 26.02.11, and 26.11.13. Other releases were not checked for that flag, so check the release before relying on it.
- The flat format was checked against WinUtil's own validator (`Update-WinUtilSelections`, 26.11.13). The legacy format has not been run through WinUtil's importer.

## Tests

```powershell
python -m unittest discover -s tests -v
```

## Project layout

```
app.py                       Flask routes and app state
services/github_service.py   Stable release list (GitHub API, with cache fallback)
services/catalogue_service.py  applications.json loading and normalisation
services/config_service.py   Saved selection and working selection
services/icon_service.py     Website icon lookup, caching and miss tracking
services/winutil_format.py   Flat and legacy export/import
services/storage.py          Atomic JSON writes
templates/, static/          Web UI
tests/                       Unit tests for the format rules and icon lookup
```
