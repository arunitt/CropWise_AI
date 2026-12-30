"""Rank suggestions from the stored mandi values."""
import sqlite3
from contextlib import closing
from difflib import SequenceMatcher
from functools import lru_cache

from app.database import connect_readonly_database
from app.market_repository import SuggestionField, find_suggestion_values, get_import_revision


def normalize_text(value: str) -> str:
    """Use the importer's whitespace rules."""
    return " ".join(value.split())


@lru_cache(maxsize=128)
def _cached_values(
    path: str, revision: int, field: SuggestionField, state: str | None, district: str | None
) -> tuple[str, ...]:
    # The committed import revision is part of the cache key.
    with closing(connect_readonly_database(path)) as connection:
        return find_suggestion_values(connection, field, state, district)


def suggest_values(
    connection: sqlite3.Connection,
    field: SuggestionField,
    query: str,
    state: str | None,
    district: str | None,
    limit: int | None = None,
) -> tuple[bool, list[str]]:
    """Return exact, prefix, partial or sufficiently close spelling matches."""
    term = normalize_text(query).casefold()
    state = normalize_text(state) if state is not None else None
    district = normalize_text(district) if district is not None else None
    # An explicitly empty parent must never broaden the search.
    if (field in ("district", "commodity") and state == "") or (field == "commodity" and district == ""):
        return False, []
    if field == "state":
        state = district = None
    elif field == "district":
        district = None

    path = connection.execute("PRAGMA database_list").fetchone()[2]
    if path:
        revision = get_import_revision(connection)
        values = _cached_values(path, revision, field, state, district)
    else:
        values = find_suggestion_values(connection, field, state, district)

    # Sort before deduplication so capitalization variants have a stable display value.
    unique = {}
    for value in sorted(values, key=lambda item: (item.casefold(), item)):
        unique.setdefault(normalize_text(value).casefold(), value)
    cap = None if limit is None or limit <= 0 else limit
    if not term:
        return False, list(unique.values())[:cap]
    direct = []
    for key, value in unique.items():
        if key == term:
            direct.append((0, key, value))
        elif key.startswith(term):
            direct.append((1, key, value))
        elif term in key:
            direct.append((2, key, value))
    if direct:
        return term in unique, [item[2] for item in sorted(direct)[:cap]]
    if len(term) < 4:
        return False, []

    fuzzy = []
    for key, value in unique.items():
        if abs(len(key) - len(term)) > max(2, len(term) // 3):
            continue
        score = SequenceMatcher(None, term, key).ratio()
        if score >= 0.78:
            fuzzy.append((-score, key, value))
    return False, [item[2] for item in sorted(fuzzy)[:cap]]
