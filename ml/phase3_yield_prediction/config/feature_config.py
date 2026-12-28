"""Feature configuration, allowlist, exclusions, and paths for the Yield Prediction model.

All Yield Prediction model artifacts live inside ml/phase3_yield_prediction/.
The Crop Success model and existing application code are never modified.
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[3]
PHASE3_ROOT = Path(__file__).resolve().parents[1]

# Reused read-only Crop Success / v1 compatibility catalogue
CROP_PROFILES_PATH = PROJECT_ROOT / "data" / "synthetic_india_v1" / "crop_profiles.json"
REGION_PROFILES_PATH = PROJECT_ROOT / "data" / "synthetic_india_v1" / "region_profiles.json"

DATA_DIR = PHASE3_ROOT / "data"
DATASET_PATH = DATA_DIR / "phase3_yield_dataset.csv"
MODELS_DIR = PHASE3_ROOT / "models"
REPORTS_DIR = PHASE3_ROOT / "reports"

TARGET_COL = "yield_tonnes_per_hectare"
GROUP_COL = "scenario_id"
STAGE_COL = "prediction_stage"
RANDOM_SEED = 20261228
SIMULATION_VERSION = "1.0.0"

EXPECTED_SCENARIOS = 5000
EXPECTED_RECORDS = 10000
EXPECTED_CROPS = 50
EXPECTED_COMBOS = 746
EXPECTED_STATES_UTS = 36

# All columns in the generated CSV (ordered by logical group)
DATASET_COLUMNS: list[str] = [
    # Identifiers & synthetic provenance
    "record_id", "scenario_id", "record_status", "is_synthetic", "simulation_version", "random_seed",
    # Prediction timing
    "prediction_stage", "prediction_date", "observation_progress_frac",
    # A. Crop features (no variety)
    "crop_id", "crop_name", "crop_category", "crop_duration_days",
    # B. Location features
    "state", "district", "agro_climatic_zone",
    # C. Season features
    "season", "year",
    # D. Soil features + source metadata
    "soil_type", "soil_type_source",
    "soil_ph", "soil_ph_source",
    "nitrogen_kg_ha", "nitrogen_source",
    "phosphorus_kg_ha", "phosphorus_source",
    "potassium_kg_ha", "potassium_source",
    "organic_carbon", "organic_carbon_source",
    # E. Weather features (timing-safe; no complete realized season weather)
    "weather_rainfall_mm", "weather_temp_min_c", "weather_temp_max_c", "weather_temp_avg_c", "weather_humidity_pct",
    "weather_hist_rainfall_mm", "weather_hist_temp_min_c", "weather_hist_temp_max_c", "weather_hist_temp_avg_c", "weather_hist_humidity_pct",
    "weather_obs_rainfall_mm", "weather_obs_temp_min_c", "weather_obs_temp_max_c", "weather_obs_temp_avg_c", "weather_obs_humidity_pct",
    "weather_forecast_rainfall_mm", "weather_forecast_temp_min_c", "weather_forecast_temp_max_c", "weather_forecast_temp_avg_c", "weather_forecast_humidity_pct",
    "weather_hist_source", "weather_obs_source", "weather_forecast_source", "weather_data_source",
    # F. Water features
    "irrigation_availability", "irrigation_type",
    # G. Farming features
    "fertilizer_type", "fertilizer_quantity_kg_ha",
    "organic_manure_usage", "organic_manure_quantity_kg_ha",
    "farming_method", "sowing_date", "sowing_month", "previous_crop",
    # Target & derivation columns (area & production MUST NEVER be ML input features)
    "harvested_area_hectares", "production_tonnes", "yield_tonnes_per_hectare",
]

# Strict ML feature allowlist (NO target, NO production, NO harvested_area, NO IDs/future weather)
CATEGORICAL_FEATURES: list[str] = [
    "prediction_stage",
    "crop_id",
    "crop_name",
    "crop_category",
    "state",
    "district",
    "agro_climatic_zone",
    "season",
    "soil_type",
    "soil_type_source",
    "soil_ph_source",
    "nitrogen_source",
    "phosphorus_source",
    "potassium_source",
    "organic_carbon_source",
    "weather_hist_source",
    "weather_obs_source",
    "weather_forecast_source",
    "weather_data_source",
    "irrigation_availability",
    "irrigation_type",
    "fertilizer_type",
    "organic_manure_usage",
    "farming_method",
    "previous_crop",
]

NUMERIC_FEATURES: list[str] = [
    "observation_progress_frac",
    "crop_duration_days",
    "year",
    "soil_ph",
    "nitrogen_kg_ha",
    "phosphorus_kg_ha",
    "potassium_kg_ha",
    "organic_carbon",
    "weather_rainfall_mm",
    "weather_temp_min_c",
    "weather_temp_max_c",
    "weather_temp_avg_c",
    "weather_humidity_pct",
    "weather_hist_rainfall_mm",
    "weather_hist_temp_min_c",
    "weather_hist_temp_max_c",
    "weather_hist_temp_avg_c",
    "weather_hist_humidity_pct",
    "weather_obs_rainfall_mm",
    "weather_obs_temp_min_c",
    "weather_obs_temp_max_c",
    "weather_obs_temp_avg_c",
    "weather_obs_humidity_pct",
    "weather_forecast_rainfall_mm",
    "weather_forecast_temp_min_c",
    "weather_forecast_temp_max_c",
    "weather_forecast_temp_avg_c",
    "weather_forecast_humidity_pct",
    "fertilizer_quantity_kg_ha",
    "organic_manure_quantity_kg_ha",
    "sowing_month",
]

ALL_FEATURES: list[str] = CATEGORICAL_FEATURES + NUMERIC_FEATURES

EXCLUDED_FEATURES_AND_REASONS: dict[str, str] = {
    "yield_tonnes_per_hectare": "Target variable.",
    "production_tonnes": "Target leakage (yield = production / harvested_area).",
    "harvested_area_hectares": "Target leakage / denominator used to compute yield.",
    "record_id": "Row identifier metadata.",
    "scenario_id": "Group split key only; must not be memorized as a predictor.",
    "record_status": "Constant synthetic provenance label.",
    "is_synthetic": "Constant synthetic provenance flag.",
    "simulation_version": "Metadata.",
    "random_seed": "Metadata.",
    "prediction_date": "Raw ISO date string; timing captured by prediction_stage and observation_progress_frac.",
    "sowing_date": "Raw ISO date string; represented numerically by sowing_month.",
}

# Logical groups for missing-input evaluation
FEATURE_GROUPS: dict[str, list[str]] = {
    "soil_lab_nutrients": ["nitrogen_kg_ha", "phosphorus_kg_ha", "potassium_kg_ha", "organic_carbon"],
    "soil_ph_and_type": ["soil_type", "soil_ph"],
    "weather_all": [
        "weather_rainfall_mm", "weather_temp_min_c", "weather_temp_max_c",
        "weather_temp_avg_c", "weather_humidity_pct",
        "weather_hist_rainfall_mm", "weather_hist_temp_min_c", "weather_hist_temp_max_c",
        "weather_hist_temp_avg_c", "weather_hist_humidity_pct",
        "weather_obs_rainfall_mm", "weather_obs_temp_min_c", "weather_obs_temp_max_c",
        "weather_obs_temp_avg_c", "weather_obs_humidity_pct",
        "weather_forecast_rainfall_mm", "weather_forecast_temp_min_c", "weather_forecast_temp_max_c",
        "weather_forecast_temp_avg_c", "weather_forecast_humidity_pct",
    ],
    "irrigation": ["irrigation_availability", "irrigation_type"],
    "farming_practices": [
        "fertilizer_type", "fertilizer_quantity_kg_ha",
        "organic_manure_usage", "organic_manure_quantity_kg_ha",
        "farming_method", "previous_crop",
    ],
}


def load_dataset_rows(path: Path = DATASET_PATH) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def rows_to_feature_matrix(rows: list[dict[str, Any]]) -> list[list[Any]]:
    """Convert raw row dicts to a 2D list aligned with ALL_FEATURES.

    Numeric blanks become float('nan') (no silent fabrication).
    Categorical blanks become explicit '__MISSING__' token.
    """
    matrix: list[list[Any]] = []
    for row in rows:
        item: list[Any] = []
        for col in CATEGORICAL_FEATURES:
            val = row.get(col)
            if val is None or str(val).strip() == "":
                item.append("__MISSING__")
            else:
                item.append(str(val).strip())
        for col in NUMERIC_FEATURES:
            val = row.get(col)
            if val is None or str(val).strip() == "":
                item.append(float("nan"))
            else:
                item.append(float(val))
        matrix.append(item)
    return matrix
