"""FastAPI entry point for the CropWise AI backend."""

import sqlite3
from contextlib import closing
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel

from app.database import connect_readonly_database
from app.market_data import MarketPriceResponse, ResourceName, fetch_market_prices
from app.market_repository import SuggestionField, find_observations
from app.mandi_suggestions import suggest_values
from app.ml_routes import router as ml_router
from app.weather_routes import router as weather_router


app = FastAPI(
    title="CropWise AI API",
    version="0.1.0",
    description="Local API for traceable agricultural information.",
)
app.include_router(weather_router)
app.include_router(ml_router)


class MandiObservation(BaseModel):
    id: int
    state: str
    district: str
    market: str
    commodity: str
    variety: str
    grade: str
    arrival_date: str
    min_price: str
    max_price: str
    modal_price: str
    source: str
    needs_review: bool


class MandiPricePage(BaseModel):
    records: list[MandiObservation]
    total: int
    limit: int
    offset: int


class MandiSuggestions(BaseModel):
    field: SuggestionField
    query: str
    exact_match: bool
    status: Literal["exact_match", "suggestions_available", "not_found"]
    suggestions: list[str]


@app.get("/api/v1/mandi-suggestions", response_model=MandiSuggestions)
def get_mandi_suggestions(
    field: SuggestionField,
    q: Annotated[str, Query(max_length=100)] = "",
    state: Annotated[str | None, Query(max_length=80)] = None,
    district: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=0, le=5000)] = 0,
) -> MandiSuggestions:
    """Offer optional suggestions while allowing arbitrary search text."""
    try:
        with closing(connect_readonly_database()) as connection:
            exact, suggestions = suggest_values(connection, field, q, state, district, limit)
    except (sqlite3.Error, OSError):
        raise HTTPException(status_code=503, detail="Mandi database is unavailable.") from None
    status = "exact_match" if exact else "suggestions_available" if suggestions else "not_found"
    return MandiSuggestions(field=field, query=q, exact_match=exact, status=status, suggestions=suggestions)


@app.get("/api/v1/mandi-prices", response_model=MandiPricePage)
def get_mandi_prices(
    district: Annotated[str | None, Query(max_length=100)] = None,
    commodity: Annotated[str | None, Query(max_length=100)] = None,
    state: Annotated[str | None, Query(max_length=80)] = None,
    market: Annotated[str | None, Query(max_length=120)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> MandiPricePage:
    """Read a page of stored mandi observations."""
    try:
        with closing(connect_readonly_database()) as connection:
            records, total = find_observations(
                connection, district=district, commodity=commodity, state=state,
                market=market, limit=limit, offset=offset,
            )
    except (sqlite3.Error, OSError):
        raise HTTPException(status_code=503, detail="Mandi database is unavailable.") from None
    return MandiPricePage(records=records, total=total, limit=limit, offset=offset)


@app.get("/api/v1/market-prices", response_model=MarketPriceResponse)
async def get_market_prices(
    resource: ResourceName = "history",
    state: Annotated[str, Query(min_length=1, max_length=80)] = "Rajasthan",
    district: Annotated[str | None, Query(max_length=100)] = None,
    commodity: Annotated[str | None, Query(max_length=100)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> MarketPriceResponse:
    """Return a page of current or historical AGMARKNET mandi prices."""
    return await fetch_market_prices(
        resource=resource,
        state=state,
        district=district,
        commodity=commodity,
        limit=limit,
        offset=offset,
    )


@app.get("/health")
async def health() -> dict[str, str]:
    """Report that the local API process is running."""
    return {"status": "ok"}
