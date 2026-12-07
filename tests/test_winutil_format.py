import unittest

from services import winutil_format
from services.catalogue_service import internal_key, parse_catalogue
from services.winutil_format import ImportRejected

APPS = parse_catalogue({
    "WPFInstall7zip": {"content": "7-Zip", "category": "Utilities", "winget": "7zip.7zip", "choco": "7zip"},
    "git": {"content": "Git", "category": "Development", "winget": "Git.Git", "choco": "na"},
    "vlc": {"content": "VLC", "category": "Media", "winget": "VideoLAN.VLC", "choco": "vlc"},
})


class FormatTests(unittest.TestCase):
    def test_era_boundary(self):
        self.assertEqual(winutil_format.export_format("26.02.11"), "legacy")
        self.assertEqual(winutil_format.export_format("26.02.18"), "flat")

    def test_flat_export_uses_selection_keys_in_catalogue_order(self):
        config = winutil_format.build_export("26.11.13", {"vlc", "7zip", "missing"}, APPS)
        self.assertEqual(config, ["WPFInstall7zip", "WPFInstallvlc"])

    def test_flat_export_of_empty_selection_is_empty_array(self):
        self.assertEqual(winutil_format.build_export("26.11.13", set(), APPS), [])

    def test_legacy_export_shape(self):
        config = winutil_format.build_export("26.02.11", {"git"}, APPS)
        self.assertEqual(config["WPFInstall"], ["WPFInstallgit"])
        self.assertEqual(config["Install"], [{"winget": "Git.Git", "choco": ""}])
        self.assertEqual(config["WPFTweaks"], [])
        self.assertEqual(config["WPFFeature"], [])

    def test_flat_import_reports_unknown_and_unsupported_entries(self):
        result = winutil_format.parse_import(
            ["WPFInstall7zip", "WPFInstallnope", "WPFTweaksDebloat", "garbage"], APPS)
        self.assertEqual(result.format, "flat")
        self.assertEqual(result.selected, {"7zip"})
        self.assertEqual(result.unknown, ["WPFInstallnope", "garbage"])
        self.assertEqual(result.unsupported, ["WPFTweaksDebloat"])

    def test_legacy_import_reads_install_sections_and_ignores_install_list(self):
        payload = {"Install": [{"winget": "x", "choco": "y"}], "WPFTweaks": [], "WPFInstall": ["WPFInstallvlc"]}
        result = winutil_format.parse_import(payload, APPS)
        self.assertEqual(result.format, "legacy")
        self.assertEqual(result.selected, {"vlc"})

    def test_import_with_no_matching_apps_is_rejected(self):
        with self.assertRaises(ImportRejected):
            winutil_format.parse_import(["WPFInstallnope"], APPS)

    def test_empty_import_clears_selection(self):
        result = winutil_format.parse_import([], APPS)
        self.assertEqual(result.selected, set())

    def test_catalogue_key_prefix_and_na_values(self):
        self.assertEqual(internal_key("WPFInstall7zip"), "7zip")
        self.assertEqual(internal_key("git"), "git")
        self.assertIsNone(APPS["git"]["choco"])


if __name__ == "__main__":
    unittest.main()
