"""Feature allowlist, exclusions, target definition, and read-only loader for the Crop Success model.

Source dataset (never modified by the Crop Success model):
    data/synthetic_india_v1/synthetic_india_dataset.csv
"""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATASET_PATH = PROJECT_ROOT / "data" / "synthetic_india_v1" / "synthetic_india_dataset.csv"
CROP_PROFILES_PATH = PROJECT_ROOT / "data" / "synthetic_india_v1" / "crop_profiles.json"
TARGET_COL = "crop_success_label"
SUCCESS_THRESHOLD_RATIO = 0.70

# Explicit allowlist of observable features available at farmer inference time.
CATEGORICAL_FEATURES: list[str] = [
    # Crop & season
    "crop_id",
    "crop_category",
    "crop_cycle_type",
    "season",
    # Location (canonical geographic context; district excluded to avoid memorizing IDs)
    "state",
    "region_group",
    "agro_climatic_zone",
    # Soil (all optional)
    "soil_type",
    "regional_soil_group",
    # Water (optional)
    "irrigation_source",
    # Farming practices & rotation (all optional)
    "previous_crop",
    "previous_season",
    "fertilizer_type",
    "organic_manure_usage",
    "farming_method",
    "land_preparation_method",
]

NUMERIC_FEATURES: list[str] = [
    # Sowing calendar (derived from farmer sowing_date)
    "sowing_month",
    "sowing_day_of_year",
    # Coordinates (auto-retrieved from confirmed place / GPS)
    "latitude",
    "longitude",
    # Soil measurements (all optional; missing left as NaN)
    "soil_ph",
    "soil_nitrogen_kg_ha",
    "soil_phosphorus_kg_ha",
    "soil_potassium_kg_ha",
    "soil_organic_carbon_pct",
    # Seasonal weather (auto-retrieved; optional / may be unavailable)
    "weather_mean_temperature_c",
    "weather_max_temperature_c",
    "weather_min_temperature_c",
    "weather_rainfall_mm",
    "weather_relative_humidity_pct",
    "weather_solar_radiation_mj_m2_day",
    "weather_et0_mm",
    "weather_wind_speed_m_s",
    "weather_cloud_cover_pct",
    # Practice rates (optional)
    "fertilizer_quantity_kg_ha",
    "manure_quantity_t_ha",
]

MISSING_INDICATOR_FEATURES: list[str] = [
    "missing_soil_type",
    "missing_soil_ph",
    "missing_npk",
    "missing_organic_carbon",
    "missing_farming_practices",
    "missing_previous_crop",
    "missing_weather",
    "missing_irrigation",
]

ALL_FEATURES: list[str] = CATEGORICAL_FEATURES + NUMERIC_FEATURES + MISSING_INDICATOR_FEATURES

# Grouped feature definitions used for missing-input ablation and ranking explanations.
INPUT_GROUPS: dict[str, dict[str, list[str]]] = {
    "soil_type": {
        "cols": ["soil_type", "regional_soil_group"],
        "flag": ["missing_soil_type"],
    },
    "soil_ph": {
        "cols": ["soil_ph"],
        "flag": ["missing_soil_ph"],
    },
    "npk": {
        "cols": ["soil_nitrogen_kg_ha", "soil_phosphorus_kg_ha", "soil_potassium_kg_ha"],
        "flag": ["missing_npk"],
    },
    "organic_carbon": {
        "cols": ["soil_organic_carbon_pct"],
        "flag": ["missing_organic_carbon"],
    },
    "farming_practices": {
        "cols": [
            "fertilizer_type", "fertilizer_quantity_kg_ha",
            "organic_manure_usage", "manure_quantity_t_ha",
            "farming_method", "land_preparation_method",
        ],
        "flag": ["missing_farming_practices"],
    },
    "previous_crop": {
        "cols": ["previous_crop", "previous_season"],
        "flag": ["missing_previous_crop"],
    },
    "weather": {
        "cols": [
            "weather_mean_temperature_c", "weather_max_temperature_c", "weather_min_temperature_c",
            "weather_rainfall_mm", "weather_relative_humidity_pct", "weather_solar_radiation_mj_m2_day",
            "weather_et0_mm", "weather_wind_speed_m_s", "weather_cloud_cover_pct",
        ],
        "flag": ["missing_weather"],
    },
    "irrigation": {
        "cols": ["irrigation_source"],
        "flag": ["missing_irrigation"],
    },
}

EXCLUDED_FEATURES_AND_REASONS: dict[str, str] = {
    "crop_success_label": "Target variable.",
    "simulated_yield_t_ha": "Target leakage (directly determines crop_success_label).",
    "simulated_yield_band": "Target leakage (ordinal bucket of yield ratio).",
    "sim_scenario_target": "Simulation regime label (target leakage).",
    "sim_attainable_yield_t_ha": "Simulation diagnostic / target denominator.",
    "sim_f_temp": "Simulation diagnostic (internal biophysical factor).",
    "sim_f_water": "Simulation diagnostic (internal biophysical factor).",
    "sim_f_humidity": "Simulation diagnostic (internal biophysical factor).",
    "sim_f_soil": "Simulation diagnostic (internal biophysical factor).",
    "sim_f_nutrient": "Simulation diagnostic (internal biophysical factor).",
    "sim_f_management": "Simulation diagnostic (internal biophysical factor).",
    "sim_limiting_factor": "Simulation diagnostic (target-related).",
    "sim_critical_collapse": "Simulation diagnostic (directly indicates severe failure).",
    "sim_stress_index": "Simulation diagnostic (near-identical to yield ratio).",
    "sim_yield_ratio_to_attainable": "Target leakage (yield / attainable_yield).",
    "sim_success_threshold_ratio": "Constant metadata.",
    "sim_confidence": "Simulation metadata.",
    "sim_source_ids": "Simulation provenance metadata.",
    "sowing_timing": "Scenario proxy leak: 'very_late' maps 100% (1,000/1,000) to severe failure in simulator.",
    "irrigation_water_supplied_mm": "Derived from unobserved crop water gap; farmers normally know irrigation_source, not exact mm applied.",
    "expected_harvest_date": "Derived post-sowing from species duration; redundant with crop_id + sowing_date.",
    "crop_duration_days": "Species-level derived constant range; mostly redundant with crop_id.",
    "land_area": "Target is per-hectare harvest success, not total production; unused by simulator.",
    "crop_year": "Synthetic rotation label (2016..2024); excluded to prevent arbitrary year memorization.",
    "district": "High cardinality (100+ districts across 5,000 rows); state/region_group/agro_climatic_zone/lat/lon generalize better.",
    "record_id": "Identifier metadata.",
    "record_status": "Constant synthetic provenance label.",
    "is_synthetic": "Constant synthetic provenance flag.",
    "simulation_version": "Metadata.",
    "random_seed": "Metadata.",
    "missing_input_profile": "Dataset generation metadata (would leak generation profile).",
    "input_completeness_pct": "Redundant aggregate of the 8 explicit missing_* indicator columns.",
    "state_iso_code": "Duplicate identifier for state.",
    "crop_name": "Duplicate display name for crop_id.",
    "scientific_name": "Duplicate identifier for crop_id.",
    "sowing_date": "Raw ISO date string; represented numerically via sowing_month and sowing_day_of_year.",
    "soil_type_basis": "UI provenance metadata (not an agronomic predictor).",
    "soil_test_protocol": "UI provenance metadata (not an agronomic predictor).",
    "soil_test_date": "Lab report date metadata (not directly predictive in static simulation).",
    "weather_data_status": "Redundant with missing_weather indicator.",
}


def load_raw_rows(path: Path = DATASET_PATH) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def rows_to_feature_matrix(rows: list[dict[str, Any]]) -> list[list[Any]]:
    """Convert raw CSV/dict rows to a 2D list aligned with ALL_FEATURES.

    Missing numeric values become float('nan') (never fabricated).
    Missing categorical values become the explicit '__MISSING__' token so
    missingness is preserved distinctly from every real category.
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
        for col in MISSING_INDICATOR_FEATURES:
            val = row.get(col)
            item.append(float(val) if val not in (None, "") else 0.0)
        matrix.append(item)
    return matrix
