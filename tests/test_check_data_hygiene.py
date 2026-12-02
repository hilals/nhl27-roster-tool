"""Unit tests for scripts/check_data_hygiene.py and export_package hygiene."""

import io
import os
import sys
import tempfile
import unittest
import zipfile

# Add repo directories to sys.path
HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO_ROOT, "scripts"))
sys.path.insert(0, os.path.join(REPO_ROOT, "tool"))
sys.path.insert(0, os.path.join(REPO_ROOT, "tool", "gui"))

from check_data_hygiene import find_violations, normalize_path, MAX_FILE_SIZE_BYTES
import model
import nhlapi
import ops


class TestCheckDataHygiene(unittest.TestCase):

    def test_normalize_path(self):
        self.assertEqual(normalize_path(r"data\ea.txt"), "data/ea.txt")
        self.assertEqual(normalize_path("./data/ea.txt"), "data/ea.txt")
        self.assertEqual(normalize_path("/data/ea.txt"), "data/ea.txt")

    def test_clean_files_pass(self):
        clean_files = [
            "DATA_POLICY.md",
            "ROADMAP.md",
            "data/README.md",
            "data/prospect_countries.txt",
            "tool/gui/server.py",
            "tool/gui/model.py",
            "tool/lineup.py",
            "tool/nhlapi.py",
            "scripts/check_data_hygiene.py",
        ]
        violations = find_violations(clean_files)
        self.assertEqual(violations, [], f"Unexpected violations for clean files: {violations}")

    def test_config_json_detected(self):
        configs = ["config.json", "tool/config.json", "deep/nested/config.json"]
        violations = find_violations(configs)
        violated_paths = [v[0] for v in violations]
        self.assertEqual(sorted(violated_paths), sorted(configs))

    def test_bak_files_and_directories_detected(self):
        bak_files = [
            "tool/lineup.py.bak_exact",
            "tool/lineup.py.bak_exact2",
            "something.bak",
            "dir.bak/file.txt",
            "path/to/file.bak_old",
        ]
        violations = find_violations(bak_files)
        violated_paths = [v[0] for v in violations]
        self.assertEqual(sorted(violated_paths), sorted(bak_files))

    def test_roster_custom_folders_and_contents_detected(self):
        roster_files = [
            "RosterCustom0",
            "RosterCustom4",
            "RosterCustom4/DATA",
            "RosterCustom4/INDEX",
            "RosterCustom4/sce_sys/param.sfo",
            "savedata/CUSA37933/RosterCustom5/DATA",
            "RosterCustom4.bak_uniform_start",
            "RosterCustom4.zip",
        ]
        violations = find_violations(roster_files)
        violated_paths = [v[0] for v in violations]
        self.assertEqual(sorted(violated_paths), sorted(roster_files))

    def test_ps5_faceoff_saves_detected(self):
        prohibited = [
            "_SaveData/PPSA34063/Profile0/DATA",
            "Faceoff-v0.40.0/_SaveData",
            "sce_sys/param.bin",
            "sce_sys/blocks.bin",
            "Profile0/DATA",
            "BeAPro12",
            "scratch/RosterCustom0.db",
        ]
        violations = find_violations(prohibited)
        violated_paths = [v[0] for v in violations]
        self.assertEqual(sorted(violated_paths), sorted(prohibited))

    def test_roster_backups_and_user_dirs_detected(self):
        prohibited = [
            "RosterBackups/before_gui_20261020",
            "savedata/RosterBackups/backup.zip",
            "user/home/1000/savedata/CUSA37933",
            "user/portrait_override/56000.dds",
            "roster.db",
            "param.sfo",
        ]
        violations = find_violations(prohibited)
        violated_paths = [v[0] for v in violations]
        self.assertEqual(sorted(violated_paths), sorted(prohibited))

    def test_ea_dumps_detected(self):
        ea_files = [
            "data/ea.txt",
            "data/ea300.txt",
            "data/ea_attr_extra.txt",
            "data/decode_round2.json",
        ]
        violations = find_violations(ea_files)
        violated_paths = [v[0] for v in violations]
        self.assertEqual(sorted(violated_paths), sorted(ea_files))

    def test_scraped_datasets_detected(self):
        scraped_files = [
            "data/ahl_rosters.txt",
            "data/dfo_lines.py",
            "data/nhlratings.txt",
            "data/ovr_manual.txt",
        ]
        violations = find_violations(scraped_files)
        violated_paths = [v[0] for v in violations]
        self.assertEqual(sorted(violated_paths), sorted(scraped_files))

    def test_caches_and_logs_detected(self):
        cache_files = [
            "data/api32.txt",
            "data/api32.txt.prev",
            "data/api32.txt.new",
            "data/api32_hands.json",
            "data/api9.txt",
            "data/bio.txt",
            "data/draft_picks.txt",
            "data/mtl.txt",
            "data/prospects.txt",
            "data/prospects_report.txt",
            "data/dfo_cache.json",
            "data/teamsel_log.txt",
        ]
        violations = find_violations(cache_files)
        violated_paths = [v[0] for v in violations]
        self.assertEqual(sorted(violated_paths), sorted(cache_files))

    def test_file_size_limit_detected(self):
        file_sizes = {
            "small_file.txt": 1024,
            "normal_file.py": 100 * 1024,
            "huge_data.bin": 6 * 1024 * 1024,  # 6 MB (> 5 MB)
        }
        violations = find_violations(list(file_sizes.keys()), file_sizes=file_sizes)
        violated_paths = [v[0] for v in violations]
        self.assertIn("huge_data.bin", violated_paths)
        self.assertNotIn("small_file.txt", violated_paths)
        self.assertNotIn("normal_file.py", violated_paths)


class TestExportPackageHygiene(unittest.TestCase):
    """Audit ops.export_package output in a temporary folder against the denylist."""

    def setUp(self):
        self.orig_saves = model.SAVES
        self.temp_dir = tempfile.TemporaryDirectory()
        self.saves_dir = os.path.join(self.temp_dir.name, "savedata")
        model.SAVES = self.saves_dir

        # Create a mock slot directory with standard roster files
        self.slot_name = "RosterCustom5"
        self.slot_dir = os.path.join(self.saves_dir, self.slot_name)
        os.makedirs(os.path.join(self.slot_dir, "sce_sys"), exist_ok=True)

        with open(os.path.join(self.slot_dir, "DATA"), "wb") as f:
            f.write(b"MOCK_ROSTER_DATA_LZ4")
        with open(os.path.join(self.slot_dir, "INDEX"), "wb") as f:
            f.write(b"MOCK_INDEX_RosterCustom5")
        with open(os.path.join(self.slot_dir, "NAME"), "wb") as f:
            f.write(b"RosterCustom5")
        with open(os.path.join(self.slot_dir, "sce_sys", "param.sfo"), "wb") as f:
            f.write(b"MOCK_PARAM_SFO")
        with open(os.path.join(self.slot_dir, "sce_sys", "icon0.png"), "wb") as f:
            f.write(b"\x89PNG\r\n\x1a\n")

    def tearDown(self):
        model.SAVES = self.orig_saves
        self.temp_dir.cleanup()

    def test_export_package_builds_clean_zip_without_denylisted_files(self):
        class MockModel:
            slot = self.slot_name
            edited = set()

        pkg_name, zip_bytes = ops.export_package(MockModel(), title="TestClean")
        zip_path = os.path.join(self.temp_dir.name, pkg_name)
        with open(zip_path, "wb") as f:
            f.write(zip_bytes)

        # Inspect zip contents
        with zipfile.ZipFile(zip_path, "r") as z:
            entries = z.namelist()

        # Must include required installer files and slot files
        self.assertTrue(any(e.endswith("/install-roster.ps1") for e in entries))
        self.assertTrue(any(e.endswith("/install-roster.bat") for e in entries))
        self.assertTrue(any(e.endswith("/INSTALL.txt") for e in entries))
        self.assertTrue(any(e.endswith("/slot/DATA") for e in entries))
        self.assertTrue(any(e.endswith("/slot/INDEX") for e in entries))
        self.assertTrue(any(e.endswith("/slot/NAME") for e in entries))

        # Check against the hygiene denylist:
        # No portraits (.dds), backups (.bak), config.json, user dirs, or files > 5MB
        for entry in entries:
            norm = entry.lower()
            self.assertFalse(norm.endswith(".dds"), f"Prohibited portrait (.dds) in export zip: {entry}")
            self.assertFalse(".bak" in norm, f"Prohibited backup file in export zip: {entry}")
            self.assertFalse(norm.endswith("config.json"), f"Prohibited config.json in export zip: {entry}")
            self.assertFalse("rosterbackups" in norm, f"Prohibited RosterBackups in export zip: {entry}")
            self.assertFalse("ea.txt" in norm or "ea300.txt" in norm, f"Prohibited EA data in export zip: {entry}")
            self.assertFalse("nhlratings.txt" in norm or "ahl_rosters.txt" in norm, f"Prohibited scrape in export zip: {entry}")

    def test_export_package_filters_out_rogue_files_in_slot(self):
        # Place rogue files in the slot folder
        with open(os.path.join(self.slot_dir, "portrait.dds"), "wb") as f:
            f.write(b"ROGUE_PORTRAIT_DDS")
        with open(os.path.join(self.slot_dir, "DATA.bak_old"), "wb") as f:
            f.write(b"ROGUE_BACKUP_FILE")
        with open(os.path.join(self.slot_dir, "config.json"), "wb") as f:
            f.write(b'{"secret": "path"}')
        with open(os.path.join(self.slot_dir, ".hidden"), "wb") as f:
            f.write(b"HIDDEN")

        class MockModel:
            slot = self.slot_name
            edited = set()

        pkg_name, zip_bytes = ops.export_package(MockModel(), title="TestFilter")
        zip_path = os.path.join(self.temp_dir.name, pkg_name)
        with open(zip_path, "wb") as f:
            f.write(zip_bytes)

        with zipfile.ZipFile(zip_path, "r") as z:
            entries = z.namelist()

        entry_basenames = [os.path.basename(e) for e in entries]
        self.assertNotIn("portrait.dds", entry_basenames)
        self.assertNotIn("DATA.bak_old", entry_basenames)
        self.assertNotIn("config.json", entry_basenames)
        self.assertNotIn(".hidden", entry_basenames)


class TestMissingCacheDegradation(unittest.TestCase):
    """Verify that absent cache files degrade gracefully without exceptions."""

    def test_nhlapi_load_cache_on_missing_path(self):
        missing_txt = os.path.join(REPO_ROOT, "data", "nonexistent_cache_test.txt")
        missing_json = os.path.join(REPO_ROOT, "data", "nonexistent_cache_test.json")

        self.assertFalse(os.path.exists(missing_txt))
        self.assertFalse(os.path.exists(missing_json))

        # Must return empty dict with no exception
        res_txt = nhlapi.load_cache(missing_txt)
        self.assertEqual(res_txt, {})

        res_json = nhlapi.load_cache(missing_json)
        self.assertEqual(res_json, {})

    def test_ops_real_rosters_with_missing_cache(self):
        orig_api_txt = ops.sync_ops.API_TXT   # the package re-export is static; real_rosters reads sync_ops' module global
        try:
            missing_path = os.path.join(REPO_ROOT, "data", "nonexistent_api32_test.txt")
            self.assertFalse(os.path.exists(missing_path))
            ops.sync_ops.API_TXT = missing_path

            # With refresh=False, must not attempt download and must return empty result without error
            rosters, info = ops.real_rosters(refresh=False)
            self.assertEqual(rosters, {})
            self.assertEqual(info.get("source"), "saved")
            self.assertEqual(info.get("as_of"), "never")
            self.assertTrue(len(info.get("warning", "")) > 0)
        finally:
            ops.sync_ops.API_TXT = orig_api_txt


if __name__ == "__main__":
    unittest.main()
