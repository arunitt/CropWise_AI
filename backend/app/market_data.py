"""AGMARKNET requests and source-field normalization."""

from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from typing import Literal

import httpx
from fastapi import HTTPException
from pydantic import BaseModel

from app.settings import DATA_GOV_IN_API_KEY


ResourceName = Literal["current", "history"]

RESOURCE_IDS: dict[ResourceName, str] = {
    "current": "9ef84268-d588-465a-a308-a864a43d0070",
    "history": "35985678-0d79-46b4-9ed6-6f13308a1d24",
}

RESOURCE_FIELDS: dict[ResourceName, dict[str, str]] = {
    "current": {
        "state": "state",
        "district": "district",
        "commodity": "commodity",
    },
    "history": {
        "state": "State",
        "district": "District",
        "commodity": "Commodity",
    },
}


class MarketPrice(BaseModel):
    arrival_date: str | None = None
    state: str | None = None
    district: str | None = None
    market: str | None = None
    commodity: str | None = None
    variety: str | None = None
    grade: str | None = None
    min_price_inr_per_quintal: Decimal | None = None
    max_price_inr_per_quintal: Decimal | None = None
    modal_price_inr_per_quintal: Decimal | None = None


class MarketPriceResponse(BaseModel):
    source: str = "AGMARKNET via data.gov.in"
    resource: ResourceName
    resource_id: str
    fetched_at_utc: datetime
    filters: dict[str, str]
    result_count: int
    total_available: int | None = None
    offset: int
    limit: int
    records: list[MarketPrice]


def _as_text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def _as_decimal(value: object) -> Decimal | None:
    text = _as_text(value)
    if text is None or text.upper() in {"NA", "N/A", "-"}:
        return None
    try:
        return Decimal(text)
    except InvalidOperation:
        return None


def _normalize_record(record: dict[str, object], resource: ResourceName) -> MarketPrice:
    if resource == "history":
        return MarketPrice(
            arrival_date=_as_text(record.get("Arrival_Date")),
            state=_as_text(record.get("State")),
            district=_as_text(record.get("District")),
            market=_as_text(record.get("Market")),
            commodity=_as_text(record.get("Commodity")),
            variety=_as_text(record.get("Variety")),
            grade=_as_text(record.get("Grade")),
            min_price_inr_per_quintal=_as_decimal(record.get("Min_Price")),
            max_price_inr_per_quintal=_as_decimal(record.get("Max_Price")),
            modal_price_inr_per_quintal=_as_decimal(record.get("Modal_Price")),
        )

    return MarketPrice(
        arrival_date=_as_text(record.get("arrival_date")),
        state=_as_text(record.get("state")),
        district=_as_text(record.get("district")),
        market=_as_text(record.get("market")),
        commodity=_as_text(record.get("commodity")),
        variety=_as_text(record.get("variety")),
        grade=_as_text(record.get("grade")),
        min_price_inr_per_quintal=_as_decimal(record.get("min_price")),
        max_price_inr_per_quintal=_as_decimal(record.get("max_price")),
        modal_price_inr_per_quintal=_as_decimal(record.get("modal_price")),
    )


async def fetch_market_prices(
    *,
    resource: ResourceName,
    state: str,
    district: str | None,
    commodity: str | None,
    limit: int,
    offset: int,
) -> MarketPriceResponse:
    """Fetch one bounded page of prices without exposing provider credentials."""
    if not DATA_GOV_IN_API_KEY:
        raise HTTPException(
            status_code=503,
            detail="AGMARKNET is not configured. Set DATA_GOV_IN_API_KEY in the local .env file.",
        )

    fields = RESOURCE_FIELDS[resource]
    filters = {"state": state}
    if district:
        filters["district"] = district
    if commodity:
        filters["commodity"] = commodity

    params: dict[str, str | int] = {
        "api-key": DATA_GOV_IN_API_KEY,
        "format": "json",
        "limit": limit,
        "offset": offset,
    }
    for filter_name, value in filters.items():
        params[f"filters[{fields[filter_name]}]"] = value

    url = f"https://api.data.gov.in/resource/{RESOURCE_IDS[resource]}"
    try:
        async with httpx.AsyncClient(timeout=15.0) as client:
            response = await client.get(url, params=params)
    except httpx.TimeoutException:
        raise HTTPException(
            status_code=504,
            detail="AGMARKNET did not respond before the request timed out.",
        ) from None
    except httpx.RequestError:
        raise HTTPException(
            status_code=502,
            detail="AGMARKNET is temporarily unreachable.",
        ) from None

    if response.status_code == 429:
        raise HTTPException(
            status_code=503,
            detail="AGMARKNET rate limit reached. Try again later.",
        )
    if response.status_code in {401, 403}:
        raise HTTPException(
            status_code=502,
            detail="AGMARKNET rejected the configured key or resource access.",
        )
    if response.is_error:
        raise HTTPException(
            status_code=502,
            detail="AGMARKNET returned an unsuccessful response.",
        )

    try:
        payload = response.json()
        if not isinstance(payload, dict):
            raise ValueError("response body is not an object")
        if "error" in payload:
            raise ValueError("provider returned an API error")
        raw_records = payload.get("records", [])
        if not isinstance(raw_records, list):
            raise ValueError("records is not a list")
        records = [
            _normalize_record(record, resource)
            for record in raw_records
            if isinstance(record, dict)
        ]
        total_value = payload.get("total")
        total_available = int(total_value) if total_value is not None else None
    except (ValueError, TypeError):
        raise HTTPException(
            status_code=502,
            detail="AGMARKNET returned data in an unexpected format.",
        ) from None

    return MarketPriceResponse(
        resource=resource,
        resource_id=RESOURCE_IDS[resource],
        fetched_at_utc=datetime.now(UTC),
        filters=filters,
        result_count=len(records),
        total_available=total_available,
        offset=offset,
        limit=limit,
        records=records,
    )
