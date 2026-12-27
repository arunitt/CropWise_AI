"""Import local AGMARKNET CSV or XLSX files into SQLite."""
import argparse
import csv
import hashlib
import io
import json
import posixpath
import sqlite3
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from zipfile import ZipFile

from app.database import connect_database
from app.market_repository import save_observation

PROJECT_ROOT = Path(__file__).resolve().parents[2]
COLUMNS = {
    "State": "state", "District": "district", "Market": "market",
    "Commodity": "commodity", "Variety": "variety", "Grade": "grade",
    "Arrival_Date": "arrival_date", "Min_x0020_Price": "min_price",
    "Max_x0020_Price": "max_price", "Modal_x0020_Price": "modal_price",
}
PRICE_FIELDS = ("min_price", "max_price", "modal_price")
TEXT_FIELDS = ("state", "district", "market", "commodity", "variety", "grade")


def discover_files(directory: Path) -> list[Path]:
    """Find supported files, including a file literally named .csv."""
    if not directory.is_dir():
        raise ValueError(f"Input directory does not exist: {directory}")
    return sorted(
        (path for path in directory.iterdir() if path.is_file()
         and not path.name.startswith("~$")
         and path.name.lower().endswith((".csv", ".xlsx"))),
        key=lambda path: path.name.casefold(),
    )


def _xlsx_numeric_values(content: bytes, sheet_title: str) -> dict[str, str]:
    """Read numeric cell text from the workbook to avoid a float conversion."""
    main = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
    rel = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
    with ZipFile(io.BytesIO(content)) as archive:
        workbook = ET.fromstring(archive.read("xl/workbook.xml"))
        sheet = next(item for item in workbook.findall(f"{main}sheets/{main}sheet")
                     if item.attrib["name"] == sheet_title)
        relation_id = sheet.attrib[f"{rel}id"]
        relations = ET.fromstring(archive.read("xl/_rels/workbook.xml.rels"))
        target = next(item.attrib["Target"] for item in relations if item.attrib["Id"] == relation_id)
        location = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join("xl", target))
        root = ET.fromstring(archive.read(location))
        return {
            cell.attrib["r"]: value.text
            for cell in root.iter(f"{main}c")
            if cell.attrib.get("t", "n") == "n"
            and (value := cell.find(f"{main}v")) is not None and value.text is not None
        }


def read_rows(content: bytes, filename: str) -> list[list]:
    """Read one worksheet or CSV, retaining the original cell values."""
    if filename.lower().endswith(".csv"):
        return list(csv.reader(io.StringIO(content.decode("utf-8-sig"), newline=""), strict=True))
    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(content), read_only=False, data_only=False)
    try:
        if len(workbook.worksheets) != 1:
            raise ValueError("XLSX must contain exactly one worksheet.")
        sheet = workbook.worksheets[0]
        numeric_values = _xlsx_numeric_values(content, sheet.title)
        return [
            [numeric_values.get(cell.coordinate, cell.value) if cell.data_type == "n"
             else cell.value for cell in row]
            for row in sheet.iter_rows()
        ]
    finally:
        workbook.close()


def _price_text(value: object) -> str:
    try:
        amount = Decimal(str(value).strip())
    except InvalidOperation as error:
        raise ValueError("must be a decimal number") from error
    if not amount.is_finite() or amount < 0:
        raise ValueError("must be finite and nonnegative")
    if abs(amount.adjusted()) > 100:
        raise ValueError("decimal magnitude is too large")
    text = format(amount, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return "0" if amount == 0 else text


def validate_row(headers: list[str], row: list) -> tuple[dict[str, str], list[str]]:
    if len(row) != len(headers):
        return {}, ["Column count does not match the header."]
    source = dict(zip(headers, row))
    values = {}
    errors = []
    for column, field in COLUMNS.items():
        value = source.get(column)
        if field in TEXT_FIELDS:
            text = " ".join(str(value).split()) if value is not None else ""
            if not text:
                errors.append(f"{column} is required.")
            values[field] = text
        elif field == "arrival_date":
            try:
                if isinstance(value, datetime):
                    parsed = value.date()
                elif isinstance(value, date):
                    parsed = value
                else:
                    text = str(value).strip()
                    try:
                        parsed = datetime.strptime(text, "%d/%m/%Y").date()
                    except ValueError:
                        parsed = date.fromisoformat(text)
                values[field] = parsed.isoformat()
            except (ValueError, TypeError):
                errors.append(f"{column} must be a valid DD/MM/YYYY or ISO date.")
        else:
            try:
                values[field] = _price_text(value)
            except ValueError as error:
                errors.append(f"{column} {error}.")
    if all(field in values for field in PRICE_FIELDS):
        if not Decimal(values["min_price"]) <= Decimal(values["modal_price"]) <= Decimal(values["max_price"]):
            errors.append("Prices must satisfy minimum <= modal <= maximum.")
    return values, errors


def _json_value(value: object) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Unsupported cell type: {type(value).__name__}")


def import_file(path: Path, database: Path) -> dict:
    """Import a snapshot of a file. Failed batches can be retried safely."""
    content = path.read_bytes()
    file_hash = hashlib.sha256(content).hexdigest()
    connection = connect_database(database)
    try:
        connection.execute("BEGIN IMMEDIATE")
        batch = connection.execute(
            "SELECT * FROM import_batches WHERE file_hash = ?", (file_hash,)
        ).fetchone()
        if batch and batch["status"] in ("completed", "completed_with_errors"):
            connection.commit()
            return {**{key: batch[key] for key in SUMMARY_FIELDS}, "status": "already_imported"}
        now = datetime.now(timezone.utc).isoformat()
        if batch:
            batch_id = batch["id"]
            connection.execute(
                """UPDATE import_batches SET status = 'processing', imported_at = ?,
                attempt_count = attempt_count + 1, error = NULL WHERE id = ?""", (now, batch_id)
            )
        else:
            cursor = connection.execute(
                """INSERT INTO import_batches (file_hash, filename, original_file, status, imported_at)
                VALUES (?, ?, ?, 'processing', ?)""", (file_hash, path.name, content, now)
            )
            batch_id = cursor.lastrowid

        connection.execute("SAVEPOINT import_data")
        try:
            rows = read_rows(content, path.name)
            if not rows:
                raise ValueError("File is empty.")
            headers = [str(value).strip() if value is not None else "" for value in rows[0]]
            if len(set(headers)) != len(headers) or not set(COLUMNS).issubset(headers):
                raise ValueError("Header contains duplicates or is missing required columns.")
            valid = invalid = inserted = duplicates = 0
            for number, row in enumerate(rows[1:], start=2):
                values, errors = validate_row(headers, row)
                observation_id = None
                if errors:
                    invalid += 1
                else:
                    observation_id, is_new = save_observation(connection, values)
                    valid += 1
                    inserted += int(is_new)
                    duplicates += int(not is_new)
                connection.execute(
                    """INSERT INTO import_rows
                    (batch_id, row_number, original_values, validation_errors, observation_id)
                    VALUES (?, ?, ?, ?, ?)""",
                    (batch_id, number, json.dumps(row, ensure_ascii=False, default=_json_value),
                     json.dumps(errors, ensure_ascii=False), observation_id),
                )
            conflicts = connection.execute(
                """SELECT COUNT(*) FROM import_rows r JOIN market_observations o
                ON o.id = r.observation_id WHERE r.batch_id = ? AND o.needs_review = 1""",
                (batch_id,),
            ).fetchone()[0]
            status = "completed_with_errors" if invalid else "completed"
            connection.execute(
                """UPDATE import_batches SET status = ?, row_count = ?, valid_count = ?,
                invalid_count = ?, inserted_count = ?, duplicate_count = ?, conflict_count = ?
                WHERE id = ?""",
                (status, valid + invalid, valid, invalid, inserted, duplicates, conflicts, batch_id),
            )
            connection.execute("RELEASE import_data")
        except Exception as error:
            connection.execute("ROLLBACK TO import_data")
            connection.execute("RELEASE import_data")
            connection.execute(
                "UPDATE import_batches SET status = 'failed', error = ? WHERE id = ?",
                (f"{type(error).__name__}: {error}", batch_id),
            )
        connection.commit()
        result = connection.execute("SELECT * FROM import_batches WHERE id = ?", (batch_id,)).fetchone()
        return {key: result[key] for key in SUMMARY_FIELDS}
    finally:
        connection.close()


SUMMARY_FIELDS = (
    "id", "filename", "status", "attempt_count", "row_count", "valid_count",
    "invalid_count", "inserted_count", "duplicate_count", "conflict_count", "error",
)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, help="Import a specific CSV or XLSX file.")
    parser.add_argument("--input-dir", type=Path, default=PROJECT_ROOT / "data" / "input")
    parser.add_argument("--database", type=Path, default=PROJECT_ROOT / "data" / "cropwise.sqlite3")
    args = parser.parse_args()
    try:
        if args.file:
            selected = args.file
            if not selected.name.lower().endswith((".csv", ".xlsx")):
                raise ValueError("Only CSV and XLSX files are supported.")
        else:
            files = discover_files(args.input_dir)
            if not files:
                raise ValueError("No CSV or XLSX files found.")
            if len(files) > 1:
                raise ValueError("Multiple files found. Select one with --file: " + ", ".join(p.name for p in files))
            selected = files[0]
        result = import_file(selected, args.database)
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return 1 if result["status"] == "failed" else 0
    except (OSError, ValueError, sqlite3.Error) as error:
        print(f"Import could not start: {error}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
