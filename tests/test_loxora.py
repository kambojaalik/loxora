"""LOXORA unit tests. Run: python -m unittest discover -s tests -v
No network, no real credentials: Sheets tests use a placeholder config
in a temp directory; Overpass response is mocked.
"""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from loxora_core.cleaner import clean_business, clean_value          # noqa: E402
from loxora_core.deduplicator import deduplicate_businesses          # noqa: E402
from loxora_core.sheets_writer import sync_to_google_sheets, test_connection  # noqa: E402
from providers.csv_import import discover_csv                        # noqa: E402
from providers.overpass_provider import OverpassProvider, build_query  # noqa: E402
import providers.overpass_provider as op                             # noqa: E402
import run_manager                                                   # noqa: E402


class TestCleaner(unittest.TestCase):
    def test_never_fabricates_rating_or_phone(self):
        row = {"name": "  Test Bakery ", "address": "1 Main St"}
        out = clean_business(row, default_city="Fazilka", default_category="Bakeries")
        self.assertEqual(out["name"], "Test Bakery")
        self.assertEqual(out["rating"], "")
        self.assertEqual(out["review_count"], "")
        self.assertEqual(out["phone"], "")
        self.assertEqual(out["city"], "Fazilka")

    def test_null_like_values_blank(self):
        self.assertEqual(clean_value(None), "")
        self.assertEqual(clean_value(" nan "), "")
        self.assertEqual(clean_value("NULL"), "")

    def test_aliases_and_supplied_rating_kept(self):
        out = clean_business({"title": "Cafe", "lng": "74.0", "lat": "30.0",
                              "place_id": "p1", "review_rating": "4.5"})
        self.assertEqual(out["name"], "Cafe")
        self.assertEqual(out["longitude"], "74.0")
        self.assertEqual(out["provider_id"], "p1")
        self.assertEqual(out["rating"], "4.5")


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


class TestCsvProvider(unittest.TestCase):
    def test_sample_csv_maps_to_canonical(self):
        sample = ROOT / "sample_businesses.csv"
        rows = discover_csv(str(sample), category="Bakeries", city="Fazilka")
        self.assertEqual(len(rows), 2)
        cleaned = [clean_business(r, default_city="Fazilka") for r in rows]
        self.assertEqual(cleaned[0]["name"], "Example Bakery One")
        self.assertEqual(cleaned[0]["rating"], "")
        self.assertEqual(cleaned[0]["provider"], "csv_import")


class TestOverpassProvider(unittest.TestCase):
    def test_query_uses_tag_and_city(self):
        q = build_query("Fazilka, Punjab", "Bakeries")
        self.assertIn('shop"="bakery"', q)
        self.assertIn("Fazilka", q)
        self.assertNotIn("{city}", q)

    def test_discover_parses_and_blanks_rating(self):
        payload = {"elements": [
            {"type": "node", "id": 1, "lat": 30.4, "lon": 74.0,
             "tags": {"name": "Bakery X", "shop": "bakery",
                      "addr:city": "Fazilka", "phone": "1234567"}},
            {"type": "way", "id": 2, "center": {"lat": 30.5, "lon": 74.1},
             "tags": {"amenity": "cafe"}},
        ]}

        class Resp:
            status_code = 200
            def json(self): return payload

        with patch.object(op.requests, "get", return_value=Resp()), \
             patch.object(op.time, "sleep", lambda *_: None):
            rows = OverpassProvider().discover("Bakeries", "Fazilka")
        self.assertEqual(len(rows), 1)  # nameless element skipped
        self.assertEqual(rows[0]["provider_id"], "node/1")
        self.assertEqual(rows[0]["rating"], "")
        self.assertEqual(rows[0]["review_count"], "")


class TestSheetsSimulation(unittest.TestCase):
    def test_placeholder_config_fails_gracefully(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            cfg = root / "config"
            cfg.mkdir(parents=True)
            (cfg / "google_sheets_config.json").write_text(json.dumps({
                "spreadsheet_id": "YOUR_SPREADSHEET_ID_HERE",
                "credentials_file": "config/google_service_account.json",
            }), encoding="utf-8")
            ok, msg = test_connection(root)
            self.assertFalse(ok)
            self.assertIn("placeholder", msg.lower())
            self.assertFalse(sync_to_google_sheets([], "run-x", root))


class TestRunIsolation(unittest.TestCase):
    def test_two_runs_delete_one_preserves_other(self):
        import app_main
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for rid, city in (("aaaaaaaa-1111", "Fazilka"), ("bbbbbbbb-2222", "Ludhiana")):
                run_manager.create_run_manifest(
                    rid, city, "Bakeries", "csv", "2026-12-10 00:00:00", 2, 2, root=root)
                p = run_manager.runs_dir(root) / f"run-{rid}" / "unique_businesses.json"
                p.write_text("[]", encoding="utf-8")
            result = app_main.perform_deletion("aaaaaaaa-1111", root)
            self.assertEqual(result["skipped_application"], 0)
            self.assertIsNone(run_manager.get_run_manifest("aaaaaaaa-1111", root))
            self.assertIsNotNone(run_manager.get_run_manifest("bbbbbbbb-2222", root))
            self.assertTrue((run_manager.runs_dir(root) / "run-bbbbbbbb-2222"
                             / "unique_businesses.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
