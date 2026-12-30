"""Tests for the standalone mandi importer."""
import csv
from contextlib import closing, redirect_stdout
import io
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

from openpyxl import Workbook

from unittest.mock import patch
from app.mandi_import import COLUMNS, discover_files, import_file, main

HEADERS = list(COLUMNS)
ROW = ["Rajasthan", " Jaipur ", " Jaipur ", "Wheat", "Lokwan", "FAQ",
       "21/12/2026", "100.10", "200.20", "150.150"]


class MandiImportTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.database = self.root / "test.sqlite3"

    def csv_file(self, name, rows, headers=HEADERS):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream)
        writer.writerow(headers)
        writer.writerows(rows)
        path = self.root / name
        path.write_bytes(stream.getvalue().encode("utf-8"))
        return path

    def query(self, sql):
        with closing(sqlite3.connect(self.database)) as connection:
            return connection.execute(sql).fetchall()

    def test_first_import_preserves_original(self):
        path = self.csv_file("prices.csv", [ROW])
        original = path.read_bytes()
        result = import_file(path, self.database)
        self.assertEqual((result["status"], result["inserted_count"]), ("completed", 1))
        self.assertEqual(path.read_bytes(), original)
        self.assertEqual(self.query("SELECT original_file FROM import_batches")[0][0], original)
        self.assertEqual(json.loads(self.query("SELECT original_values FROM import_rows")[0][0]), ROW)
        self.assertEqual(self.query("SELECT district, arrival_date FROM market_observations"),
                         [("Jaipur", "2026-12-21")])

    def test_reimport_same_file(self):
        path = self.csv_file("prices.csv", [ROW])
        import_file(path, self.database)
        self.assertEqual(import_file(path, self.database)["status"], "already_imported")
        self.assertEqual(self.query("SELECT COUNT(*) FROM import_batches"), [(1,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM import_rows"), [(1,)])

    def test_different_files_same_normalized_observation(self):
        first = self.csv_file("one.csv", [ROW])
        changed = ROW.copy()
        changed[1], changed[7] = "Jaipur", "100.1000"
        second = self.csv_file("two.csv", [changed])
        import_file(first, self.database)
        result = import_file(second, self.database)
        self.assertEqual((result["inserted_count"], result["duplicate_count"]), (0, 1))
        self.assertEqual(self.query("SELECT COUNT(*) FROM market_observations"), [(1,)])
        self.assertEqual(self.query("SELECT COUNT(*) FROM import_rows"), [(2,)])

    def test_conflicting_prices_are_preserved_and_flagged(self):
        first = self.csv_file("one.csv", [ROW])
        changed = ROW.copy()
        changed[9] = "160"
        second = self.csv_file("two.csv", [changed])
        import_file(first, self.database)
        result = import_file(second, self.database)
        self.assertEqual(result["conflict_count"], 1)
        self.assertEqual(self.query("SELECT modal_price, needs_review FROM market_observations ORDER BY id"),
                         [("150.15", 1), ("160", 1)])

    def test_invalid_rows_are_retained(self):
        bad_date, bad_price, wrong_order = ROW.copy(), ROW.copy(), ROW.copy()
        bad_date[6], bad_price[8], wrong_order[9] = "31/02/2026", "NaN", "300"
        result = import_file(self.csv_file("bad.csv", [bad_date, bad_price, wrong_order, ["short"]]),
                             self.database)
        self.assertEqual((result["status"], result["invalid_count"]), ("completed_with_errors", 4))
        self.assertEqual(self.query("SELECT COUNT(*) FROM market_observations"), [(0,)])
        self.assertTrue(all(json.loads(row[0]) for row in self.query("SELECT validation_errors FROM import_rows")))

    def test_decimal_precision(self):
        precise = ROW.copy()
        precise[7:] = ["0.123456789012345678901", "1", "0.999999999999999999999"]
        import_file(self.csv_file("precision.csv", [precise]), self.database)
        self.assertEqual(self.query("SELECT min_price, modal_price FROM market_observations"),
                         [(precise[7], precise[9])])

    def test_historical_dates_are_preserved(self):
        older = ROW.copy()
        older[6] = "20/12/2026"
        import_file(self.csv_file("new.csv", [ROW]), self.database)
        import_file(self.csv_file("old.csv", [older]), self.database)
        self.assertEqual(self.query("SELECT arrival_date FROM market_observations ORDER BY arrival_date"),
                         [("2026-12-20",), ("2026-12-21",)])

    def test_csv_and_xlsx_discovery_and_reading(self):
        csv_path = self.csv_file(".csv", [ROW])
        xlsx_path = self.root / "Any Name.XLSX"
        workbook = Workbook()
        workbook.active.append(HEADERS)
        workbook.active.append(ROW)
        workbook.save(xlsx_path)
        self.assertEqual(set(discover_files(self.root)), {csv_path, xlsx_path})
        result = import_file(xlsx_path, self.database)
        self.assertEqual((result["status"], result["inserted_count"]), ("completed", 1))
        self.assertEqual(import_file(csv_path, self.database)["duplicate_count"], 1)

    def test_cli_refuses_multiple_files(self):
        self.csv_file("one.csv", [ROW])
        self.csv_file("two.csv", [ROW])
        output = io.StringIO()
        arguments = ["mandi_import", "--input-dir", str(self.root), "--database", str(self.database)]
        with patch("sys.argv", arguments), redirect_stdout(output):
            self.assertEqual(main(), 1)
        self.assertIn("Multiple files found", output.getvalue())
        self.assertFalse(self.database.exists())

    def test_xlsx_numeric_lexeme_is_preserved(self):
        path = self.root / "numbers.xlsx"
        workbook = Workbook()
        workbook.active.append(HEADERS)
        numeric = ROW.copy()
        numeric[7] = 0.1
        workbook.active.append(numeric)
        workbook.save(path)
        content = io.BytesIO()
        with ZipFile(path) as source, ZipFile(content, "w", ZIP_DEFLATED) as destination:
            for item in source.infolist():
                data = source.read(item.filename)
                if item.filename == "xl/worksheets/sheet1.xml":
                    data = data.replace(b"<v>0.1</v>", b"<v>0.123456789012345678901</v>")
                destination.writestr(item, data)
        path.write_bytes(content.getvalue())
        import_file(path, self.database)
        self.assertEqual(self.query("SELECT min_price FROM market_observations"),
                         [("0.123456789012345678901",)])

    def test_failed_import_is_tracked_and_retryable(self):
        path = self.csv_file("bad-header.csv", [ROW], ["wrong"])
        first = import_file(path, self.database)
        second = import_file(path, self.database)
        self.assertEqual((first["status"], second["status"], second["attempt_count"]),
                         ("failed", "failed", 2))
        self.assertEqual(self.query("SELECT COUNT(*) FROM import_rows"), [(0,)])
        self.assertTrue(second["error"])


if __name__ == "__main__":
    unittest.main()
