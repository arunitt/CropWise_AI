"""Read-only weather, geographic catalogue, district fallback, and reverse-location endpoints."""

from datetime import date, datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from app.weather import (
    ALLOWED_FORECAST_DAYS,
    DEFAULT_FORECAST_DAYS,
    WeatherMode,
    WeatherRateLimited,
    WeatherUnavailable,
    get_district_fallback,
    get_weather_catalogue,
    reverse_geocode,
    weather_provider,
)

IST = timezone(timedelta(hours=5, minutes=30))
router = APIRouter(prefix="/api/v1/weather", tags=["weather"])


def provider_error(error: WeatherUnavailable) -> HTTPException:
    if isinstance(error, WeatherRateLimited):
        return HTTPException(status_code=429, detail="Weather request budget reached. Try again later.")
    return HTTPException(status_code=503, detail="Weather provider is unavailable. Try again later.")


@router.get("")
def get_weather(
    latitude: Annotated[float, Query(ge=-90, le=90)],
    longitude: Annotated[float, Query(ge=-180, le=180)],
    mode: WeatherMode = "forecast",
    start_date: date | None = None,
    end_date: date | None = None,
    forecast_days: Annotated[int, Query(ge=1, le=16)] = DEFAULT_FORECAST_DAYS,
) -> dict:
    """Return model weather data with provider units, summary metrics, and explicit provenance."""
    if mode == "forecast":
        if start_date is not None or end_date is not None:
            raise HTTPException(422, "Dates apply only to historical and archived forecasts.")
        if forecast_days not in ALLOWED_FORECAST_DAYS:
            raise HTTPException(422, f"forecast_days must be one of {list(ALLOWED_FORECAST_DAYS)}.")
    else:
        today_ist = datetime.now(IST).date()
        earliest = date(1940, 1, 1) if mode == "historical" else date(2022, 1, 1)
        if (
            start_date is None or end_date is None or start_date < earliest
            or end_date < start_date or end_date >= today_ist
            or (end_date - start_date).days >= 31
        ):
            raise HTTPException(422, "Provide a past date range of 1 to 31 days within provider coverage.")
    try:
        return weather_provider.weather(latitude, longitude, mode, start_date, end_date, forecast_days=forecast_days)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    except WeatherUnavailable as error:
        raise provider_error(error) from None


@router.get("/catalogue")
def weather_catalogue() -> dict:
    """Return verified Indian states/UTs and districts for Weather Insights location selection."""
    return get_weather_catalogue()


@router.get("/district-fallback")
def weather_district_fallback(
    state: Annotated[str, Query(min_length=2, max_length=80)],
    district: Annotated[str, Query(min_length=2, max_length=100)],
) -> dict:
    """Return verified district-center fallback coordinates for explicit farmer confirmation."""
    return get_district_fallback(state, district)


@router.get("/locations")
def get_weather_locations(
    state: Annotated[str, Query(min_length=2, max_length=80)],
    district: Annotated[str, Query(min_length=2, max_length=100)],
    name: Annotated[str | None, Query(min_length=2, max_length=100)] = None,
) -> list[dict]:
    """Find Indian places for explicit user confirmation."""
    state, district = " ".join(state.split()), " ".join(district.split())
    name = " ".join((name if name is not None else district).split())
    if not state or len(district) < 2 or len(name) < 2:
        raise HTTPException(422, "Enter a state, district and place name.")
    try:
        return weather_provider.locations(state, district, name)
    except WeatherUnavailable as error:
        raise provider_error(error) from None


@router.get("/reverse-location")
def get_reverse_location(
    latitude: Annotated[float, Query(ge=-90, le=90)],
    longitude: Annotated[float, Query(ge=-180, le=180)],
) -> dict:
    """Resolve coordinates submitted after an explicit browser GPS action."""
    try:
        return reverse_geocode(latitude, longitude)
    except WeatherUnavailable:
        raise HTTPException(status_code=503, detail="Location lookup unavailable. Enter the location manually.") from None
