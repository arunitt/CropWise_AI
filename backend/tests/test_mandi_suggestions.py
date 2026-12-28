"""Tests for free text mandi suggestions."""
import csv
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.database import connect_database, connect_readonly_database
from app.main import app
from app.mandi_import import COLUMNS, import_file
from app.mandi_suggestions import _cached_values
from app.market_repository import get_import_revision, save_observation


class MandiSuggestionTests(unittest.TestCase):
    def setUp(self):
        _cached_values.cache_clear()
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "prices.sqlite3"
        with closing(connect_database(self.path)) as connection:
            for state, district, commodity in (
                ("Rajasthan", "Jaipur", "Wheat"),
                ("Rajasthan", "Jaipur", "Mustard"),
                ("Rajasthan", "Jodhpur", "Bajra"),
                ("Punjab", "Ludhiana", "Wheat"),
                ("Punjab", "Jaipur North", "Maize"),
                ("Uttar Pradesh", "New Agra", "Durum Wheat"),
            ):
                save_observation(connection, {
                    "state": state, "district": district, "market": district,
                    "commodity": commodity, "variety": "Local", "grade": "FAQ",
                    "arrival_date": "2026-12-21", "min_price": "100",
                    "max_price": "200", "modal_price": "150",
                })
            connection.commit()
        connection_patch = patch(
            "app.main.connect_readonly_database",
            side_effect=lambda: connect_readonly_database(self.path),
        )
        connection_patch.start()
        self.addCleanup(connection_patch.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def suggest(self, field, q, **params):
        response = self.client.get("/api/v1/mandi-suggestions", params={"field": field, "q": q, **params})
        self.assertEqual(response.status_code, 200)
        return response.json()

    def import_csv(self, name, states):
        path = Path(self.temp.name) / name
        with path.open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(COLUMNS)
            for state in states:
                writer.writerow([state, "Puri", "Puri", "Rice", "Local", "FAQ",
                                 "21/12/2026", "100", "200", "150"])
        return path

    def revision(self):
        with closing(connect_readonly_database(self.path)) as connection:
            return get_import_revision(connection)

    def test_state_prefix_partial_and_exact(self):
        prefix = self.suggest("state", "Raj")
        self.assertEqual(prefix["status"], "suggestions_available")
        self.assertEqual(prefix["suggestions"], ["Rajasthan"])
        self.assertIn("Rajasthan", self.suggest("state", "jasth")["suggestions"])
        exact = self.suggest("state", "  rAjAsThAn  ")
        self.assertEqual(exact["query"], "  rAjAsThAn  ")
        self.assertTrue(exact["exact_match"])
        self.assertEqual(exact["status"], "exact_match")
        self.assertEqual(exact["suggestions"], ["Rajasthan"])

    def test_state_typo(self):
        result = self.suggest("state", "Rajasthn")
        self.assertFalse(result["exact_match"])
        self.assertEqual(result["suggestions"][0], "Rajasthan")

    def test_districts_are_restricted_to_state(self):
        result = self.suggest("district", "Jaipur", state="  rajasthan ")
        self.assertEqual(result["suggestions"], ["Jaipur"])
        self.assertEqual(self.suggest("district", "Ludhiana", state="Rajasthan")["suggestions"], [])
        self.assertEqual(self.suggest("district", "Jaipur", state="Unknown")["suggestions"], [])

    def test_commodities_are_restricted_to_state_and_district(self):
        result = self.suggest("commodity", "st", state="Rajasthan", district="Jaipur")
        self.assertEqual(result["suggestions"], ["Mustard"])
        self.assertEqual(self.suggest("commodity", "Bajra", state="Rajasthan", district="Jaipur")["suggestions"], [])
        self.assertEqual(self.suggest("commodity", "Maize", state="Rajasthan", district="Jaipur North")["suggestions"], [])

    def test_whitespace_and_case(self):
        result = self.suggest("commodity", "  dUrUm   WhEaT  ", state="Uttar   Pradesh", district=" New  Agra ")
        self.assertTrue(result["exact_match"])
        self.assertEqual(result["suggestions"], ["Durum Wheat"])

    def test_no_match_and_empty_queries(self):
        result = self.suggest("state", "zzzzzzzzzz")
        self.assertEqual(result["status"], "not_found")
        self.assertFalse(result["exact_match"])
        self.assertEqual(result["suggestions"], [])
        for query in ("", "   "):
            with self.subTest(query=query):
                result = self.suggest("state", query, limit=2)
                self.assertEqual(result["status"], "suggestions_available")
                self.assertFalse(result["exact_match"])
                self.assertEqual(result["suggestions"], ["Punjab", "Rajasthan"])

    def test_empty_queries_respect_parent_filters(self):
        self.assertEqual(self.suggest("district", "", state="Rajasthan")["suggestions"], ["Jaipur", "Jodhpur"])
        self.assertEqual(self.suggest("commodity", "", state="Rajasthan", district="Jaipur")["suggestions"],
                         ["Mustard", "Wheat"])

    def test_validation_and_limit(self):
        url = "/api/v1/mandi-suggestions"
        for params in (
            {"field": "market", "q": "a"},
            {"field": "state", "q": "a", "limit": -1},
            {"field": "state", "q": "a", "limit": 5001},
            {"field": "state", "q": "a" * 101},
        ):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(url, params=params).status_code, 422)
        # limit=0 returns all matches (used when browsing the full suggestion list).
        self.assertEqual(
            self.suggest("state", "a", limit=0)["suggestions"],
            ["Punjab", "Rajasthan", "Uttar Pradesh"],
        )
        self.assertEqual(
            self.suggest("state", "a", limit=21)["suggestions"],
            ["Punjab", "Rajasthan", "Uttar Pradesh"],
        )
        self.assertEqual(len(self.suggest("state", "a", limit=1)["suggestions"]), 1)

    def test_arbitrary_price_filter_remains_allowed(self):
        response = self.client.get("/api/v1/mandi-prices", params={"district": "Unknown Town"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["records"], [])

    def test_catalog_refreshes_after_import(self):
        self.assertEqual(self.suggest("state", "Odisha")["suggestions"], [])
        hits = _cached_values.cache_info().hits
        self.assertEqual(self.suggest("state", "Odisha")["suggestions"], [])
        self.assertEqual(_cached_values.cache_info().hits, hits + 1)
        before = self.revision()
        result = import_file(self.import_csv("new.csv", ["Odisha"]), self.path)
        self.assertEqual(result["inserted_count"], 1)
        self.assertEqual(self.revision(), before + 1)
        self.assertTrue(self.suggest("state", "Odisha")["exact_match"])

    def test_failed_import_does_not_advance_revision(self):
        path = self.import_csv("failed.csv", ["Odisha", "Assam"])
        before = self.revision()
        calls = 0

        def fail_second(connection, values):
            nonlocal calls
            calls += 1
            if calls == 2:
                raise ValueError("Simulated import failure")
            return save_observation(connection, values)

        self.suggest("state", "Odisha")
        with patch("app.mandi_import.save_observation", side_effect=fail_second):
            result = import_file(path, self.path)
        self.assertEqual(result["status"], "failed")
        self.assertEqual(self.revision(), before)
        self.assertEqual(self.suggest("state", "Odisha")["suggestions"], [])

    def test_duplicate_import_does_not_advance_revision(self):
        first = import_file(self.import_csv("first.csv", ["Odisha"]), self.path)
        before = self.revision()
        duplicate = import_file(self.import_csv("duplicate.csv", [" Odisha "]), self.path)
        self.assertEqual(first["inserted_count"], 1)
        self.assertEqual(duplicate["status"], "completed")
        self.assertEqual(duplicate["inserted_count"], 0)
        self.assertEqual(self.revision(), before)

    def test_separate_process_import_refreshes_running_api(self):
        self.assertFalse(self.suggest("state", "Odisha")["exact_match"])
        before = self.revision()
        path = self.import_csv("external.csv", ["Odisha"])
        process = subprocess.run(
            [sys.executable, "-B", "-m", "app.mandi_import", "--file", str(path),
             "--database", str(self.path)],
            capture_output=True, text=True, check=True,
        )
        self.assertEqual(json.loads(process.stdout)["inserted_count"], 1)
        self.assertEqual(self.revision(), before + 1)
        self.assertTrue(self.suggest("state", "Odisha")["exact_match"])

    def test_missing_database_returns_503(self):
        self.path = Path(self.temp.name) / "missing.sqlite3"
        response = self.client.get("/api/v1/mandi-suggestions", params={"field": "state", "q": "Raj"})
        self.assertEqual(response.status_code, 503)
        self.assertFalse(self.path.exists())


if __name__ == "__main__":
    unittest.main()
