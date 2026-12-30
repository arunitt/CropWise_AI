"""Tests for the SQLite mandi endpoint."""
import sqlite3
import tempfile
import unittest
from contextlib import closing
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.database import connect_database, connect_readonly_database
from app.main import app
from app.market_repository import save_observation


class MandiApiTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name) / "prices.sqlite3"
        base = {
            "state": "Rajasthan", "district": "Jaipur", "market": "Jaipur",
            "commodity": "Wheat", "variety": "Local", "grade": "FAQ",
            "arrival_date": "2026-12-21", "min_price": "100.1234567890123456789",
            "max_price": "200", "modal_price": "150",
        }
        with closing(connect_database(self.path)) as connection:
            save_observation(connection, base)
            save_observation(connection, {**base, "modal_price": "151"})
            save_observation(connection, {**base, "arrival_date": "2026-12-20"})
            save_observation(connection, {**base, "state": "Punjab"})
            save_observation(connection, {**base, "district": "Kota", "commodity": "Maize"})
            connection.commit()
        self.connection_patch = patch(
            "app.main.connect_readonly_database",
            side_effect=lambda: connect_readonly_database(self.path),
        )
        self.connection_patch.start()
        self.addCleanup(self.connection_patch.stop)
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_filters_and_precision(self):
        response = self.client.get("/api/v1/mandi-prices", params={
            "district": " Jaipur ", "commodity": "wheat", "state": "Rajasthan",
        })
        self.assertEqual(response.status_code, 200)
        page = response.json()
        self.assertEqual(page["total"], 3)
        self.assertEqual(page["records"][0]["min_price"], "100.1234567890123456789")
        self.assertEqual(page["records"][0]["source"], "AGMARKNET")
        self.assertEqual(self.client.get("/api/v1/mandi-prices", params={
            "district": "Jaipur", "commodity": "Wheat",
        }).json()["total"], 4)

    def test_empty_result(self):
        response = self.client.get("/api/v1/mandi-prices", params={"district": "Unknown"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["records"], [])
        self.assertEqual(response.json()["total"], 0)

    def test_market_filter(self):
        with closing(connect_database(self.path)) as connection:
            base = {
                "state": "Rajasthan", "district": "Jaipur", "market": "Chomu",
                "commodity": "Wheat", "variety": "Local", "grade": "FAQ",
                "arrival_date": "2026-12-21", "min_price": "100", "max_price": "200",
                "modal_price": "150",
            }
            save_observation(connection, base)
            connection.commit()
        response = self.client.get("/api/v1/mandi-prices", params={"market": "Chomu"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["total"], 1)
        self.assertEqual(response.json()["records"][0]["market"], "Chomu")

    def test_filter_whitespace_normalization(self):
        with closing(connect_database(self.path)) as connection:
            save_observation(connection, {
                "state": "Uttar Pradesh", "district": "New Jaipur", "market": "Local",
                "commodity": "Durum Wheat", "variety": "Local", "grade": "FAQ",
                "arrival_date": "2026-12-21", "min_price": "100", "max_price": "200",
                "modal_price": "150",
            })
            connection.commit()
        for field, value in (
            ("district", "New   Jaipur"),
            ("commodity", "  durum   wheat  "),
            ("state", "Uttar   Pradesh"),
        ):
            with self.subTest(field=field):
                response = self.client.get("/api/v1/mandi-prices", params={field: value})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["total"], 1)
        for value in ("", "   "):
            with self.subTest(empty_filter=value):
                response = self.client.get("/api/v1/mandi-prices", params={"district": value})
                self.assertEqual(response.json()["total"], 0)

    def test_offset_bounds(self):
        for offset, status in ((0, 200), (100_000, 200), (100_001, 422), (-1, 422)):
            with self.subTest(offset=offset):
                response = self.client.get("/api/v1/mandi-prices", params={"offset": offset})
                self.assertEqual(response.status_code, status)
                if status == 200:
                    self.assertEqual(response.json()["offset"], offset)
        self.assertEqual(self.client.get("/api/v1/mandi-prices", params={
            "offset": 100_000,
        }).json()["records"], [])

    def test_pagination_is_deterministic(self):
        url = "/api/v1/mandi-prices"
        full = self.client.get(url).json()["records"]
        pages = [
            self.client.get(url, params={"limit": 2, "offset": offset}).json()["records"]
            for offset in (0, 2, 4)
        ]
        self.assertEqual([row for page in pages for row in page], full)
        self.assertEqual(len({row["id"] for row in full}), 5)
        self.assertEqual([(r["arrival_date"], r["id"]) for r in full],
                         sorted(((r["arrival_date"], r["id"]) for r in full), reverse=True))
        self.assertEqual(self.client.get(url, params={"limit": 101}).status_code, 422)

    def test_conflicting_observations_remain_flagged(self):
        records = self.client.get("/api/v1/mandi-prices", params={
            "district": "Jaipur", "state": "Rajasthan",
        }).json()["records"]
        flagged = [row for row in records if row["needs_review"]]
        self.assertEqual({row["modal_price"] for row in flagged}, {"150", "151"})

    def test_unavailable_database_returns_503_without_creating_it(self):
        self.path = Path(self.temp.name) / "missing" / "absent.sqlite3"
        response = self.client.get("/api/v1/mandi-prices")
        self.assertEqual(response.status_code, 503)
        self.assertFalse(self.path.parent.exists())

    def test_connection_is_read_only(self):
        with closing(connect_readonly_database(self.path)) as connection:
            with self.assertRaises(sqlite3.OperationalError):
                connection.execute("DELETE FROM market_observations")

    def test_existing_agmarknet_route_still_calls_provider(self):
        result = {
            "resource": "history", "resource_id": "example",
            "fetched_at_utc": datetime.now(timezone.utc), "filters": {"state": "Rajasthan"},
            "result_count": 0, "total_available": 0, "offset": 0, "limit": 20, "records": [],
        }
        with patch("app.main.fetch_market_prices", new=AsyncMock(return_value=result)) as fetch:
            response = self.client.get("/api/v1/market-prices")
        self.assertEqual(response.status_code, 200)
        fetch.assert_awaited_once_with(resource="history", state="Rajasthan", district=None,
                                       commodity=None, limit=20, offset=0)


if __name__ == "__main__":
    unittest.main()
