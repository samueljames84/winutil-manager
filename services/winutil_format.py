"""Builds and reads WinUtil configuration files for each release era."""
from dataclasses import dataclass, field

from services.catalogue_service import KEY_PREFIX, internal_key, selection_key
from services.github_service import parse_tag

FLAT_FORMAT_FROM = (26, 2, 18)
NON_APP_PREFIXES = ("WPFTweaks", "WPFToggle", "WPFFeature", "WPFAppx")


class ImportRejected(Exception):
    pass


@dataclass
class ImportResult:
    format: str
    selected: set = field(default_factory=set)
    unknown: list = field(default_factory=list)
    unsupported: list = field(default_factory=list)


def export_format(tag):
    """'flat' for releases from 26.02.18 onward, 'legacy' for earlier releases."""
    version = parse_tag(tag)
    return "flat" if version and version >= FLAT_FORMAT_FROM else "legacy"


def build_export(tag, selected_keys, apps):
    keys = [key for key in apps if key in selected_keys]
    if export_format(tag) == "flat":
        return [apps[key]["selection_key"] for key in keys]
    return {
        "Install": [{"winget": apps[key]["winget"] or "", "choco": apps[key]["choco"] or ""} for key in keys],
        "WPFTweaks": [],
        "WPFFeature": [],
        "WPFInstall": [apps[key]["selection_key"] for key in keys],
    }


def parse_import(payload, apps):
    """Read a flat or legacy WinUtil config against the apps of the selected release."""
    if isinstance(payload, list):
        fmt, entries = "flat", payload
    elif isinstance(payload, dict):
        fmt, entries = "legacy", []
        for section, value in payload.items():
            if section == "Install":
                continue
            if not isinstance(value, list):
                raise ImportRejected(f"Section '{section}' must be a list.")
            entries.extend(value)
    else:
        raise ImportRejected("A WinUtil config must be a JSON array or object.")

    if not all(isinstance(entry, str) for entry in entries):
        raise ImportRejected("Every config entry must be a text value.")

    result = ImportResult(format=fmt)
    for entry in entries:
        if entry.startswith(KEY_PREFIX):
            key = internal_key(entry)
            if key in apps:
                result.selected.add(key)
            else:
                result.unknown.append(entry)
        elif entry.startswith(NON_APP_PREFIXES):
            result.unsupported.append(entry)
        else:
            result.unknown.append(entry)

    if entries and not result.selected:
        raise ImportRejected("None of the entries match an application in this release. The current selection was kept.")
    return result
