"""HTTP routes for the Crop Success model (Find Suitable Crops) and Crop Success + Yield Prediction models (Evaluate My Crop)."""

from __future__ import annotations

from datetime import date
from typing import Literal

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.ml_service import (
    ModelArtifactUnavailable,
    UnsupportedCombinationError,
    evaluate_crop,
    get_ml_catalogue,
    recommend_crops,
)

router = APIRouter(prefix="/api/v1", tags=["ml predictions"])


class SeasonalWeatherInput(BaseModel):
    rainfall_mm: float | None = Field(default=None, ge=0)
    mean_temperature_c: float | None = None
    temp_avg_c: float | None = None
    max_temperature_c: float | None = None
    temp_max_c: float | None = None
    min_temperature_c: float | None = None
    temp_min_c: float | None = None
    relative_humidity_pct: float | None = Field(default=None, ge=0, le=100)
    humidity_pct: float | None = Field(default=None, ge=0, le=100)
    solar_radiation_mj_m2_day: float | None = Field(default=None, ge=0)
    et0_mm: float | None = Field(default=None, ge=0)
    wind_speed_m_s: float | None = Field(default=None, ge=0)
    cloud_cover_pct: float | None = Field(default=None, ge=0, le=100)


class BaseFarmMLRequest(BaseModel):
    """Shared ML input schema.

    Intentionally excludes soil.electrical_conductivity, EC unit, and land_area_unit.
    land_area (when provided) is in hectares and used ONLY for post-prediction total production.
    """

    state: str = Field(min_length=2, max_length=80)
    district: str = Field(min_length=2, max_length=100)
    season: Literal["Kharif", "Rabi", "Zaid", "Perennial"]
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)
    land_area: float | None = Field(default=None, gt=0, le=1_000_000)

    # All soil inputs optional
    soil_type: str = Field(default="", max_length=60)
    regional_soil_group: str = Field(default="", max_length=60)
    soil_ph: float | None = Field(default=None, ge=0, le=14)
    nitrogen_kg_ha: float | None = Field(default=None, ge=0)
    phosphorus_kg_ha: float | None = Field(default=None, ge=0)
    potassium_kg_ha: float | None = Field(default=None, ge=0)
    organic_carbon_pct: float | None = Field(default=None, ge=0, le=20)

    # Water / irrigation (optional)
    irrigation_availability: Literal["", "none", "limited", "adequate"] = ""
    irrigation_source: str = Field(default="", max_length=40)
    irrigation_type: str = Field(default="", max_length=40)

    # Optional farming practices & history
    fertilizer_type: str = Field(default="", max_length=40)
    fertilizer_quantity: float | None = Field(default=None, ge=0)
    fertilizer_unit: str = Field(default="kg/ha", max_length=20)
    organic_manure_usage: str = Field(default="", max_length=20)
    manure_quantity: float | None = Field(default=None, ge=0)
    manure_unit: str = Field(default="kg/ha", max_length=20)
    farming_method: str = Field(default="", max_length=40)
    land_preparation_method: str = Field(default="", max_length=40)
    previous_crop: str = Field(default="", max_length=60)
    previous_season: str = Field(default="", max_length=20)
    sowing_date: date | None = None

    # Optional externally-retrieved full-season weather (never 3-day substitute)
    seasonal_weather: SeasonalWeatherInput | None = None
    historical_weather: SeasonalWeatherInput | None = None
    observed_weather: SeasonalWeatherInput | None = None
    forecast_weather: SeasonalWeatherInput | None = None


class CropRecommendationRequest(BaseFarmMLRequest):
    """Section A: Find Suitable Crops (uses the Crop Success model only)."""


class CropEvaluationRequest(BaseFarmMLRequest):
    """Section B: Evaluate My Crop (uses the Crop Success and Yield Prediction models independently)."""

    crop_id: str = Field(min_length=1, max_length=80)
    prediction_stage: Literal["before_sowing", "during_growth"] = "before_sowing"


@router.get("/ml/catalogue")
def ml_catalogue() -> dict:
    """Return the supported 50-crop, 36-state/UT, 746-combination ML catalogue."""
    try:
        return get_ml_catalogue()
    except ModelArtifactUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


@router.post("/crop-recommendations")
def post_crop_recommendations(request: CropRecommendationRequest) -> dict:
    """Rank supported crops using the Crop Success model only (no Yield Prediction output)."""
    try:
        return recommend_crops(request.model_dump(mode="python"))
    except UnsupportedCombinationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except ModelArtifactUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None


@router.post("/crop-evaluations")
def post_crop_evaluations(request: CropEvaluationRequest) -> dict:
    """Evaluate a selected crop using the Crop Success and Yield Prediction models independently."""
    try:
        return evaluate_crop(request.model_dump(mode="python"))
    except UnsupportedCombinationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    except ModelArtifactUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from None
