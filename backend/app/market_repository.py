"""Database operations for mandi observations and import records."""
import hashlib
import json
import sqlite3
from typing import Literal


IDENTITY_FIELDS = ("state", "district", "market", "commodity", "variety", "grade", "arrival_date")
PRICE_FIELDS = ("min_price", "max_price", "modal_price")
SuggestionField = Literal["state", "district", "commodity"]
SUGGESTION_COLUMNS = {"state": "state", "district": "district", "commodity": "commodity"}


def fingerprint(values: list[str]) -> str:
    encoded = json.dumps(values, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def save_observation(connection: sqlite3.Connection, values: dict[str, str]) -> tuple[int, bool]:
    """Return the observation ID and whether it was newly inserted."""
    identity = fingerprint([values[field] for field in IDENTITY_FIELDS])
    full_hash = fingerprint([identity, *(values[field] for field in PRICE_FIELDS)])
    existing = connection.execute(
        "SELECT id FROM market_observations WHERE fingerprint = ?", (full_hash,)
    ).fetchone()
    if existing:
        return existing["id"], False

    cursor = connection.execute(
        """INSERT INTO market_observations
        (fingerprint, identity_hash, state, district, market, commodity, variety, grade,
         arrival_date, min_price, max_price, modal_price, source)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (full_hash, identity, *(values[field] for field in IDENTITY_FIELDS),
         *(values[field] for field in PRICE_FIELDS), "AGMARKNET"),
    )
    # Distinct prices for one identity remain separate observations.
    connection.execute(
        """UPDATE market_observations SET needs_review = 1
        WHERE identity_hash = ? AND
        (SELECT COUNT(*) FROM market_observations WHERE identity_hash = ?) > 1""",
        (identity, identity),
    )
    return cursor.lastrowid, True


def find_observations(
    connection: sqlite3.Connection,
    *,
    district: str | None,
    commodity: str | None,
    state: str | None,
    limit: int,
    offset: int,
    market: str | None = None,
) -> tuple[list[dict], int]:
    """Return a deterministic page of stored observations and its total count."""
    clauses = []
    parameters = []
    for clause, value in (
        ("district = ? COLLATE NOCASE", district),
        ("commodity = ? COLLATE NOCASE", commodity),
        ("state = ? COLLATE NOCASE", state),
        ("market = ? COLLATE NOCASE", market),
    ):
        if value is not None:
            clauses.append(clause)
            parameters.append(" ".join(value.split()))
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    total = connection.execute(
        "SELECT COUNT(*) FROM market_observations" + where, parameters
    ).fetchone()[0]
    rows = connection.execute(
        """SELECT id, state, district, market, commodity, variety, grade, arrival_date,
        min_price, max_price, modal_price, source, needs_review FROM market_observations"""
        + where + " ORDER BY arrival_date DESC, id DESC LIMIT ? OFFSET ?",
        (*parameters, limit, offset),
    ).fetchall()
    return [dict(row) for row in rows], total


def find_suggestion_values(
    connection: sqlite3.Connection,
    field: SuggestionField,
    state: str | None,
    district: str | None,
) -> tuple[str, ...]:
    """Read distinct values within the selected parent context."""
    column = SUGGESTION_COLUMNS[field]
    clauses = []
    parameters = []
    if field in ("district", "commodity") and state is not None:
        clauses.append("state = ? COLLATE NOCASE")
        parameters.append(state)
    if field == "commodity" and district is not None:
        clauses.append("district = ? COLLATE NOCASE")
        parameters.append(district)
    where = " WHERE " + " AND ".join(clauses) if clauses else ""
    rows = connection.execute(
        f"SELECT DISTINCT {column} FROM market_observations" + where, parameters
    )
    return tuple(row[0] for row in rows)


def get_import_revision(connection: sqlite3.Connection) -> int:
    """Count committed imports that added observations."""
    return connection.execute(
        """SELECT COUNT(*) FROM import_batches
        WHERE status IN ('completed', 'completed_with_errors') AND inserted_count > 0"""
    ).fetchone()[0]
