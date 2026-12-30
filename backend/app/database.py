"""SQLite schema for mandi imports."""
import sqlite3
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATABASE_PATH = PROJECT_ROOT / "data" / "cropwise.sqlite3"

SCHEMA = """
CREATE TABLE IF NOT EXISTS import_batches (
    id INTEGER PRIMARY KEY,
    file_hash TEXT NOT NULL UNIQUE,
    filename TEXT NOT NULL,
    original_file BLOB NOT NULL,
    status TEXT NOT NULL CHECK (status IN ('processing', 'completed', 'completed_with_errors', 'failed')),
    imported_at TEXT NOT NULL,
    attempt_count INTEGER NOT NULL DEFAULT 1,
    error TEXT,
    row_count INTEGER NOT NULL DEFAULT 0,
    valid_count INTEGER NOT NULL DEFAULT 0,
    invalid_count INTEGER NOT NULL DEFAULT 0,
    inserted_count INTEGER NOT NULL DEFAULT 0,
    duplicate_count INTEGER NOT NULL DEFAULT 0,
    conflict_count INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS market_observations (
    id INTEGER PRIMARY KEY,
    fingerprint TEXT NOT NULL UNIQUE,
    identity_hash TEXT NOT NULL,
    state TEXT NOT NULL,
    district TEXT NOT NULL,
    market TEXT NOT NULL,
    commodity TEXT NOT NULL,
    variety TEXT NOT NULL,
    grade TEXT NOT NULL,
    arrival_date TEXT NOT NULL,
    min_price TEXT NOT NULL,
    max_price TEXT NOT NULL,
    modal_price TEXT NOT NULL,
    source TEXT NOT NULL,
    needs_review INTEGER NOT NULL DEFAULT 0 CHECK (needs_review IN (0, 1))
);
CREATE INDEX IF NOT EXISTS ix_market_identity ON market_observations(identity_hash);
CREATE TABLE IF NOT EXISTS import_rows (
    id INTEGER PRIMARY KEY,
    batch_id INTEGER NOT NULL REFERENCES import_batches(id),
    row_number INTEGER NOT NULL,
    original_values TEXT NOT NULL,
    validation_errors TEXT NOT NULL,
    observation_id INTEGER REFERENCES market_observations(id),
    UNIQUE (batch_id, row_number)
);
"""


def connect_database(path: str | Path) -> sqlite3.Connection:
    """Open a database and initialize the three import tables."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(path, timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    connection.executescript(SCHEMA)
    return connection


def connect_readonly_database(path: str | Path = DEFAULT_DATABASE_PATH) -> sqlite3.Connection:
    """Open an existing database for reading without initializing it."""
    uri = Path(path).resolve().as_uri() + "?mode=ro"
    connection = sqlite3.connect(uri, uri=True, timeout=30)
    connection.row_factory = sqlite3.Row
    return connection