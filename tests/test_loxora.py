"""Offline functional tests; no real provider credentials or network calls."""

import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import app_main  # noqa: E402
import loxora_core.sheets_writer as sheets  # noqa: E402
import providers.overpass_provider as overpass  # noqa: E402
import run_manager  # noqa: E402
from loxora_core.cleaner import clean_business, clean_value  # noqa: E402
from loxora_core.deduplicator import deduplicate_businesses  # noqa: E402
from providers.base import ProviderError, get_available_providers  # noqa: E402
from providers.csv_import import CSVProvider, discover_csv  # noqa: E402
from providers.overpass_provider import OverpassProvider, build_query  # noqa: E402


class TestCleaner(unittest.TestCase):
    def test_never_fabricates_rating_or_phone(self):
        result = clean_business({"name": "  Test Bakery ", "address": "1 Main St"},
                                default_city="Fazilka", default_category="Bakeries")
        self.assertEqual(result["name"], "Test Bakery")
        self.assertEqual(result["rating"], "")
        self.assertEqual(result["review_count"], "")
        self.assertEqual(result["phone"], "")
        self.assertEqual(result["city"], "Fazilka")

    def test_null_like_values_blank(self):
        for value in (None, " nan ", "NULL", " none ", ""):
            self.assertEqual(clean_value(value), "")

    def test_aliases_and_supplied_rating_kept(self):
        result = clean_business({"title": "Cafe", "lng": "74.0", "lat": "30.0",
                                 "place_id": "p1", "review_rating": "4.5"})
        self.assertEqual(result["name"], "Cafe")
        self.assertEqual(result["longitude"], "74.0")
        self.assertEqual(result["provider_id"], "p1")
        self.assertEqual(result["rating"], "4.5")


class TestDeduplicator(unittest.TestCase):
    def test_dedup_by_phone_normalisation(self):
        rows = [
            {"name": "A", "address": "1 St", "phone": "98765-43210"},
            {"name": "A Other", "address": "2 St", "phone": "(98765) 43210"},
            {"name": "B", "address": "3 St", "phone": "111"},
        ]
        self.assertEqual(len(deduplicate_businesses(rows)), 2)

    def test_dedup_by_provider_id_and_name_address(self):
        rows = [
            {"name": "A", "address": "1 St", "provider": "overpass", "provider_id": "node/1"},
            {"name": "A", "address": "1 St", "provider": "overpass", "provider_id": "node/1"},
            {"name": "a!", "address": "1 st", "provider": "csv", "provider_id": ""},
        ]
        self.assertEqual(len(deduplicate_businesses(rows)), 1)


class TestCSVProvider(unittest.TestCase):
    def test_sample_csv_maps_to_canonical_and_defaults(self):
        rows = discover_csv(str(ROOT / "sample_businesses.csv"), category="Bakeries", city="Fazilka")
        self.assertEqual(len(rows), 2)
        cleaned = clean_business(rows[0], default_city="Fazilka", default_category="Bakeries")
        self.assertEqual(cleaned["name"], "Example Bakery One")
        self.assertEqual(cleaned["city"], "Fazilka")
        self.assertEqual(cleaned["rating"], "")
        self.assertEqual(cleaned["provider"], "csv_import")

    def test_csv_errors_are_actionable(self):
        with tempfile.TemporaryDirectory() as tmp:
            no_header = Path(tmp) / "empty.csv"
            no_header.write_text("", encoding="utf-8")
            with self.assertRaisesRegex(ProviderError, "header row"):
                CSVProvider().discover("X", "Bakeries", csv_path=no_header)
            wrong_header = Path(tmp) / "wrong.csv"
            wrong_header.write_text("phone,address\n1,Main\n", encoding="utf-8")
            with self.assertRaisesRegex(ProviderError, "name column"):
                CSVProvider().discover("X", "Bakeries", csv_path=wrong_header)

    def test_provider_registry_is_live(self):
        providers = get_available_providers()
        self.assertEqual(set(providers), {"csv", "overpass"})
        self.assertIsInstance(providers["csv"], CSVProvider)
        self.assertIsInstance(providers["overpass"], OverpassProvider)


class TestOverpassProvider(unittest.TestCase):
    def test_query_uses_category_and_exact_city_area(self):
        query = build_query("Fazilka, Punjab", "Bakeries")
        self.assertIn('shop"="bakery', query)
        self.assertIn('name"~"^Fazilka$', query)
        self.assertIn('boundary"="administrative', query)
        self.assertIn("area.cityArea", query)
        self.assertNotIn("addr:city", query)

    def test_city_is_escaped_and_unknown_category_rejected(self):
        query = build_query('A"Town, Region', "Bakeries")
        self.assertIn(r'A\"Town', query)
        with self.assertRaisesRegex(ProviderError, "Unsupported Overpass category"):
            build_query("Fazilka", "not a category")

    def test_discover_posts_once_with_user_agent_and_parses_results(self):
        response = Mock(status_code=200)
        response.json.return_value = {"elements": [
            {"type": "node", "id": 1, "lat": 30.4, "lon": 74.0,
             "tags": {"name": "Bakery X", "shop": "bakery", "phone": "1234567"}},
            {"type": "way", "id": 2, "center": {"lat": 30.5, "lon": 74.1},
             "tags": {"shop": "bakery"}},
        ]}
        session = Mock()
        session.post.return_value = response
        provider = OverpassProvider(endpoint="https://overpass.example/api/interpreter", session=session)
        with patch.object(overpass, "_wait_for_rate_limit"):
            rows = provider.discover("Fazilka, Punjab", "Bakeries")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["provider_id"], "node/1")
        self.assertEqual(rows[0]["rating"], "")
        self.assertEqual(rows[0]["review_count"], "")
        self.assertEqual(rows[0]["city"], "Fazilka, Punjab")
        kwargs = session.post.call_args.kwargs
        self.assertIn("User-Agent", kwargs["headers"])
        self.assertEqual(kwargs["timeout"], overpass.REQUEST_TIMEOUT)

    def test_busy_service_returns_actionable_error_without_retry(self):
        session = Mock()
        session.post.return_value = Mock(status_code=429)
        provider = OverpassProvider(endpoint="https://overpass.example/api/interpreter", session=session)
        with patch.object(overpass, "_wait_for_rate_limit"), self.assertRaisesRegex(ProviderError, "Wait before retrying"):
            provider.discover("Fazilka", "Bakeries")
        self.assertEqual(session.post.call_count, 1)

    def test_remote_http_endpoint_rejected(self):
        with self.assertRaisesRegex(ProviderError, "HTTPS"):
            OverpassProvider(endpoint="http://overpass.example/api/interpreter")


class TestSheets(unittest.TestCase):
    def _configure(self, root):
        config_dir = root / "config"
        config_dir.mkdir()
        (config_dir / "google_sheets_config.json").write_text(json.dumps({
            "spreadsheet_id": "SAFE_TEST_SPREADSHEET_ID",
            "credentials_file": "config/google_service_account.json",
            "tabs": {"control": "CONTROL", "all_businesses": "ALL BUSINESSES"},
        }), encoding="utf-8")
        (config_dir / "google_service_account.json").write_text("{}", encoding="utf-8")

    def test_placeholder_config_fails_gracefully(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            config_dir = root / "config"
            config_dir.mkdir()
            (config_dir / "google_sheets_config.json").write_text(json.dumps({
                "spreadsheet_id": "YOUR_SPREADSHEET_ID_HERE",
            }), encoding="utf-8")
            ok, message = sheets.test_connection(root)
            self.assertFalse(ok)
            self.assertIn("placeholder", message.lower())
            self.assertFalse(sheets.sync_to_google_sheets([], str(uuid.uuid4()), root))

    def test_sheets_export_uses_only_required_scope_and_replaces_two_tabs(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._configure(root)
            run_id = str(uuid.uuid4())
            run_manager.create_run_manifest(run_id, "Fazilka", "Bakeries", "csv",
                                            "2026-12-10T12:00:00+05:30", 1, 1,
                                            root=root)
            values = Mock()
            spreadsheets = Mock()
            spreadsheets.values.return_value = values
            service = Mock()
            service.spreadsheets.return_value = spreadsheets
            with patch.dict(os.environ, {"GOOGLE_SPREADSHEET_ID": ""}, clear=False), \
                 patch.object(sheets, "GOOGLE_AVAILABLE", True), \
                 patch.object(sheets.Credentials, "from_service_account_file", return_value=object()) as credentials, \
                 patch.object(sheets, "build", return_value=service):
                ok = sheets.sync_to_google_sheets([{"name": "Bakery", "city": "Fazilka"}], run_id, root)
            self.assertTrue(ok)
            self.assertEqual(credentials.call_args.kwargs["scopes"], sheets.DEFAULT_SCOPES)
            self.assertEqual(values.clear.call_count, 2)
            self.assertEqual(values.update.call_count, 2)
            self.assertEqual(values.clear.call_args_list[0].kwargs["range"], "'ALL BUSINESSES'!A:Z")
            self.assertEqual(values.update.call_args_list[0].kwargs["valueInputOption"], "RAW")
            self.assertEqual(values.update.call_args_list[0].kwargs["body"]["values"][0], sheets.COLUMNS)

    def test_live_connection_check_uses_mock_sheet_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            self._configure(root)
            service = Mock()
            service.spreadsheets.return_value.get.return_value.execute.return_value = {
                "properties": {"title": "Safe Test Sheet"}
            }
            with patch.dict(os.environ, {"GOOGLE_SPREADSHEET_ID": ""}, clear=False), \
                 patch.object(sheets, "GOOGLE_AVAILABLE", True), \
                 patch.object(sheets.Credentials, "from_service_account_file", return_value=object()), \
                 patch.object(sheets, "build", return_value=service):
                ok, message = sheets.test_connection(root)
            self.assertTrue(ok)
            self.assertIn("Safe Test Sheet", message)


class TestRunSafety(unittest.TestCase):
    def test_cli_deletion_previews_and_requires_exact_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            run_id = str(uuid.uuid4())
            run_manager.create_run_manifest(run_id, "Fazilka", "Bakeries", "csv",
                                            "2026-12-10T00:00:00+00:00", 1, 1,
                                            root=root)
            business_path = run_manager.run_dir(run_id, root) / "unique_businesses.json"
            business_path.write_text("[]", encoding="utf-8")
            args = ["delete-run", run_id]
            with patch.object(app_main, "PROJECT_ROOT", root), \
                 contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(app_main.main(args + ["--dry-run"]), 0)
                self.assertTrue(business_path.exists())
                with patch("builtins.input", return_value="delete"):
                    self.assertEqual(app_main.main(args), 0)
                self.assertTrue(business_path.exists())
                with patch("builtins.input", return_value="DELETE"):
                    self.assertEqual(app_main.main(args), 0)
                self.assertFalse(business_path.exists())
                self.assertIsNone(run_manager.get_run_manifest(run_id, root))

    def test_two_runs_delete_one_preserves_the_other(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            first, second = str(uuid.uuid4()), str(uuid.uuid4())
            for run_id, city in ((first, "Fazilka"), (second, "Ludhiana")):
                run_manager.create_run_manifest(run_id, city, "Bakeries", "csv",
                                                "2026-12-10T00:00:00+00:00", 2, 2,
                                                root=root)
                p = run_manager.run_dir(run_id, root) / "unique_businesses.json"
                p.write_text("[]", encoding="utf-8")
            result = app_main.perform_deletion(first, root)
            self.assertEqual(result["manifest_removed"], 1)
            self.assertIsNone(run_manager.get_run_manifest(first, root))
            self.assertIsNotNone(run_manager.get_run_manifest(second, root))
            self.assertTrue((run_manager.run_dir(second, root) / "unique_businesses.json").exists())

    def test_manifest_paths_cannot_redirect_deletion(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "do-not-delete.txt"
            outside.write_text("safe", encoding="utf-8")
            run_id = str(uuid.uuid4())
            run_manager.create_run_manifest(run_id, "Fazilka", "Bakeries", "csv",
                                            "now", 1, 1, root=root)
            manifest_path = run_manager.manifest_path(run_id, root)
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            manifest["files"] = ["../../do-not-delete.txt", str(outside)]
            manifest["input_csv"] = str(outside)
            manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
            _, preview = run_manager.delete_run(run_id, root)
            self.assertTrue(all("do-not-delete" not in item[0] for item in preview))
            run_manager.delete_run_files(run_id, root)
            self.assertEqual(outside.read_text(encoding="utf-8"), "safe")

    def test_invalid_run_ids_cannot_escape_run_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            outside = root / "manifest.json"
            outside.write_text("{}", encoding="utf-8")
            self.assertIsNone(run_manager.get_run_manifest("../../manifest", root))
            self.assertEqual(run_manager.delete_run_files("../../manifest", root)["deleted"], 0)

    def test_cli_csv_discovery_writes_a_listable_run(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sample = root / "sample.csv"
            shutil.copyfile(ROOT / "sample_businesses.csv", sample)
            with patch.object(app_main, "PROJECT_ROOT", root), contextlib.redirect_stdout(io.StringIO()):
                result = app_main.main([
                    "discover", "Fazilka, Punjab", "--category", "Bakeries",
                    "--provider", "csv", "--csv", str(sample),
                ])
            self.assertEqual(result, 0)
            runs = run_manager.list_runs(root)
            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0]["city"], "Fazilka, Punjab")
            self.assertEqual(runs[0]["unique_records"], 2)
            saved = json.loads((run_manager.run_dir(runs[0]["run_id"], root)
                                / "unique_businesses.json").read_text(encoding="utf-8"))
            self.assertEqual(saved[0]["city"], "Fazilka, Punjab")


if __name__ == "__main__":
    unittest.main(verbosity=2)
