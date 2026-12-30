"""ML integration service for the Crop Success and Yield Prediction models.

Loads the existing trained scikit-learn artifacts read-only (never retrains or
substitutes models) and exposes strictly separate feature mappers and endpoints:
  -  44-feature Crop Success classifier (Find Suitable Crops & Evaluate My Crop)
  -  56-feature Yield Prediction regressor (Evaluate My Crop ONLY)
"""

from __future__ import annotations

import json
import math
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Any

import joblib
import numpy as np

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CROP_PROFILES_PATH = PROJECT_ROOT / "data" / "synthetic_india_v1" / "crop_profiles.json"
REGION_PROFILES_PATH = PROJECT_ROOT / "data" / "synthetic_india_v1" / "region_profiles.json"

PHASE2_MODEL_PATH = PROJECT_ROOT / "ml" / "phase2_crop_success" / "artifacts" / "best_model_calibrated.joblib"
PHASE2_META_PATH = PROJECT_ROOT / "ml" / "phase2_crop_success" / "artifacts" / "model_metadata.json"

PHASE3_MODEL_PATH = PROJECT_ROOT / "ml" / "phase3_yield_prediction" / "models" / "best_yield_model.joblib"
PHASE3_META_PATH = PROJECT_ROOT / "ml" / "phase3_yield_prediction" / "models" / "model_metadata.json"

SUPPORTED_SEASONS = ("Kharif", "Rabi", "Zaid", "Perennial")

SYNTHETIC_DISCLAIMER = (
    "Experimental estimate from models trained exclusively on rule-based synthetic data. "
    "Not a validated real-world agricultural prediction or guarantee."
)

# Exact ordered feature allowlists matching trained pipelines (verified in unit tests)
PHASE2_CAT_FEATURES = (
    "crop_id", "crop_category", "crop_cycle_type", "season",
    "state", "region_group", "agro_climatic_zone",
    "soil_type", "regional_soil_group",
    "irrigation_source",
    "previous_crop", "previous_season",
    "fertilizer_type", "organic_manure_usage", "farming_method", "land_preparation_method",
)
PHASE2_NUM_FEATURES = (
    "sowing_month", "sowing_day_of_year", "latitude", "longitude",
    "soil_ph", "soil_nitrogen_kg_ha", "soil_phosphorus_kg_ha", "soil_potassium_kg_ha", "soil_organic_carbon_pct",
    "weather_mean_temperature_c", "weather_max_temperature_c", "weather_min_temperature_c",
    "weather_rainfall_mm", "weather_relative_humidity_pct", "weather_solar_radiation_mj_m2_day",
    "weather_et0_mm", "weather_wind_speed_m_s", "weather_cloud_cover_pct",
    "fertilizer_quantity_kg_ha", "manure_quantity_t_ha",
)
PHASE2_MISS_FEATURES = (
    "missing_soil_type", "missing_soil_ph", "missing_npk", "missing_organic_carbon",
    "missing_farming_practices", "missing_previous_crop", "missing_weather", "missing_irrigation",
)
PHASE2_INPUT_GROUPS: dict[str, tuple[tuple[str, ...], str]] = {
    "soil_type": (("soil_type", "regional_soil_group"), "missing_soil_type"),
    "soil_ph": (("soil_ph",), "missing_soil_ph"),
    "npk": (("soil_nitrogen_kg_ha", "soil_phosphorus_kg_ha", "soil_potassium_kg_ha"), "missing_npk"),
    "organic_carbon": (("soil_organic_carbon_pct",), "missing_organic_carbon"),
    "farming_practices": (
        ("fertilizer_type", "fertilizer_quantity_kg_ha", "organic_manure_usage",
         "manure_quantity_t_ha", "farming_method", "land_preparation_method"),
        "missing_farming_practices",
    ),
    "previous_crop": (("previous_crop", "previous_season"), "missing_previous_crop"),
    "weather": (
        ("weather_mean_temperature_c", "weather_max_temperature_c", "weather_min_temperature_c",
         "weather_rainfall_mm", "weather_relative_humidity_pct", "weather_solar_radiation_mj_m2_day",
         "weather_et0_mm", "weather_wind_speed_m_s", "weather_cloud_cover_pct"),
        "missing_weather",
    ),
    "irrigation": (("irrigation_source",), "missing_irrigation"),
}

PHASE3_CAT_FEATURES = (
    "prediction_stage", "crop_id", "crop_name", "crop_category",
    "state", "district", "agro_climatic_zone", "season",
    "soil_type", "soil_type_source", "soil_ph_source",
    "nitrogen_source", "phosphorus_source", "potassium_source", "organic_carbon_source",
    "weather_hist_source", "weather_obs_source", "weather_forecast_source", "weather_data_source",
    "irrigation_availability", "irrigation_type",
    "fertilizer_type", "organic_manure_usage", "farming_method", "previous_crop",
)
PHASE3_NUM_FEATURES = (
    "observation_progress_frac", "crop_duration_days", "year",
    "soil_ph", "nitrogen_kg_ha", "phosphorus_kg_ha", "potassium_kg_ha", "organic_carbon",
    "weather_rainfall_mm", "weather_temp_min_c", "weather_temp_max_c", "weather_temp_avg_c", "weather_humidity_pct",
    "weather_hist_rainfall_mm", "weather_hist_temp_min_c", "weather_hist_temp_max_c", "weather_hist_temp_avg_c", "weather_hist_humidity_pct",
    "weather_obs_rainfall_mm", "weather_obs_temp_min_c", "weather_obs_temp_max_c", "weather_obs_temp_avg_c", "weather_obs_humidity_pct",
    "weather_forecast_rainfall_mm", "weather_forecast_temp_min_c", "weather_forecast_temp_max_c", "weather_forecast_temp_avg_c", "weather_forecast_humidity_pct",
    "fertilizer_quantity_kg_ha", "organic_manure_quantity_kg_ha", "sowing_month",
)

# Evidence-backed input hints from Crop Success ablation & Yield Prediction missing-feature sensitivity
PHASE2_MISSING_HINTS: dict[str, str] = {
    "npk": "Add soil N-P-K test values (kg/ha) if available to refine this assessment.",
    "weather": "Full-season weather data is unavailable; this may increase uncertainty.",
    "soil_type": "Provide soil texture if known to improve this assessment.",
    "soil_ph": "Add your soil pH if you know it to help refine this assessment.",
    "farming_practices": "Share fertilizer or farming-method details if known.",
    "irrigation": "Provide irrigation information if you know it.",
    "previous_crop": "Adding your previous crop may help refine this assessment.",
}


class ModelArtifactUnavailable(RuntimeError):
    """Raised when a required model artifact or profile file cannot be loaded."""


class UnsupportedCombinationError(ValueError):
    """Raised when a state, district, season, or crop combination is not supported."""


def _clean_text(value: Any) -> str:
    return " ".join(str(value).split()).strip() if value is not None else ""


def _to_float_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        num = float(value)
    except (TypeError, ValueError):
        return None
    return num if math.isfinite(num) else None


def _convert_manure_to_t_ha(qty: float | None, unit: str) -> float | None:
    if qty is None or qty < 0:
        return None
    u = unit.strip().lower()
    if u in ("t/ha", "tonne/ha", "tonnes/ha", "tonne", "tonnes"):
        return qty
    if u in ("kg/ha", "kg"):
        return qty / 1000.0
    if u in ("quintal/ha", "quintal", "q/ha"):
        return qty / 10.0
    return None


def _convert_manure_to_kg_ha(qty: float | None, unit: str) -> float | None:
    if qty is None or qty < 0:
        return None
    u = unit.strip().lower()
    if u in ("kg/ha", "kg"):
        return qty
    if u in ("t/ha", "tonne/ha", "tonnes/ha", "tonne", "tonnes"):
        return qty * 1000.0
    if u in ("quintal/ha", "quintal", "q/ha"):
        return qty * 100.0
    return None


def _convert_fertilizer_to_kg_ha(qty: float | None, unit: str) -> float | None:
    if qty is None or qty < 0:
        return None
    u = unit.strip().lower()
    if u in ("kg/ha", "kg", ""):
        return qty
    if u in ("quintal/ha", "quintal", "q/ha"):
        return qty * 100.0
    if u in ("t/ha", "tonne/ha", "tonnes/ha", "tonne", "tonnes"):
        return qty * 1000.0
    return None


@lru_cache(maxsize=1)
def load_catalogue() -> dict[str, Any]:
    if not CROP_PROFILES_PATH.exists() or not REGION_PROFILES_PATH.exists():
        raise ModelArtifactUnavailable("Crop or region compatibility catalogue files are missing.")
    try:
        crops_raw = json.loads(CROP_PROFILES_PATH.read_text(encoding="utf-8"))["crops"]
        regions_raw = json.loads(REGION_PROFILES_PATH.read_text(encoding="utf-8"))["regions"]
    except (OSError, KeyError, json.JSONDecodeError) as exc:
        raise ModelArtifactUnavailable("Could not read crop or region compatibility catalogues.") from exc

    crops_by_id: dict[str, dict[str, Any]] = {}
    crops_list: list[dict[str, Any]] = []
    combinations: list[dict[str, str]] = []

    for c in crops_raw:
        cid = c["crop_id"]
        crops_by_id[cid] = c
        dur_min, dur_max = c["duration_days"]
        valid_seasons = sorted({s for seasons in c["valid_state_seasons"].values() for s in seasons})
        crops_list.append({
            "crop_id": cid,
            "crop_name": c["crop_name"],
            "name_hi": c.get("name_hi", c["crop_name"]),
            "crop_category": c["category"],
            "cycle_type": c["cycle_type"],
            "duration_days_min": dur_min,
            "duration_days_max": dur_max,
            "duration_days_avg": round((dur_min + dur_max) / 2),
            "valid_seasons": valid_seasons,
        })
        for state, seasons in c["valid_state_seasons"].items():
            for season in seasons:
                combinations.append({"crop_id": cid, "state": state, "season": season})

    regions_by_state: dict[str, dict[str, Any]] = {}
    states_list: list[dict[str, Any]] = []
    for r in regions_raw:
        regions_by_state[r["state"]] = r
        states_list.append({
            "state": r["state"],
            "iso_code": r["iso_code"],
            "region_group": r["region_group"],
            "agro_climatic_zone": r["agro_zone"],
            "districts": [
                {"name": d[0], "latitude": d[1], "longitude": d[2]}
                for d in r["districts"]
            ],
        })

    states_list.sort(key=lambda x: x["state"])
    crops_list.sort(key=lambda x: x["crop_name"])

    return {
        "crops_by_id": crops_by_id,
        "regions_by_state": regions_by_state,
        "crops": crops_list,
        "states": states_list,
        "seasons": list(SUPPORTED_SEASONS),
        "combinations": combinations,
    }


@lru_cache(maxsize=1)
def load_phase2_bundle() -> tuple[Any, dict[str, Any]]:
    if not PHASE2_MODEL_PATH.exists() or not PHASE2_META_PATH.exists():
        raise ModelArtifactUnavailable("Crop Success model artifacts are unavailable.")
    try:
        model = joblib.load(PHASE2_MODEL_PATH)
        meta = json.loads(PHASE2_META_PATH.read_text(encoding="utf-8"))
        return model, meta
    except Exception as exc:
        raise ModelArtifactUnavailable("Crop Success model failed to load.") from exc


@lru_cache(maxsize=1)
def load_phase3_bundle() -> tuple[Any, dict[str, Any]]:
    if not PHASE3_MODEL_PATH.exists() or not PHASE3_META_PATH.exists():
        raise ModelArtifactUnavailable("Yield Prediction model artifacts are unavailable.")
    try:
        model = joblib.load(PHASE3_MODEL_PATH)
        meta = json.loads(PHASE3_META_PATH.read_text(encoding="utf-8"))
        return model, meta
    except Exception as exc:
        raise ModelArtifactUnavailable("Yield Prediction model failed to load.") from exc


def clear_caches() -> None:
    load_catalogue.cache_clear()
    load_phase2_bundle.cache_clear()
    load_phase3_bundle.cache_clear()


def get_ml_catalogue() -> dict[str, Any]:
    cat = load_catalogue()
    return {
        "crops": cat["crops"],
        "states": cat["states"],
        "seasons": cat["seasons"],
        "valid_combinations": cat["combinations"],
        "counts": {
            "crops": len(cat["crops"]),
            "states_uts": len(cat["states"]),
            "districts": sum(len(s["districts"]) for s in cat["states"]),
            "valid_combinations": len(cat["combinations"]),
        },
        "disclaimer": SYNTHETIC_DISCLAIMER,
    }


def _resolve_location(state: str, district: str, season: str) -> tuple[dict[str, Any], dict[str, Any]]:
    cat = load_catalogue()
    s_clean = _clean_text(state)
    d_clean = _clean_text(district)
    se_clean = _clean_text(season)

    region = next((r for k, r in cat["regions_by_state"].items() if k.casefold() == s_clean.casefold()), None)
    if region is None:
        raise UnsupportedCombinationError(f"Unsupported state or UT: '{state}'.")
    if se_clean not in SUPPORTED_SEASONS:
        raise UnsupportedCombinationError(f"Unsupported season: '{season}'. Choose from {', '.join(SUPPORTED_SEASONS)}.")

    dist_entry = next(
        ({"name": d[0], "latitude": d[1], "longitude": d[2]} for d in region["districts"] if d[0].casefold() == d_clean.casefold()),
        None,
    )
    if dist_entry is None:
        raise UnsupportedCombinationError(f"Unsupported district '{district}' for state '{region['state']}'.")
    return region, dist_entry


def _resolve_crop(crop_identifier: str) -> dict[str, Any] | None:
    cat = load_catalogue()
    q = _clean_text(crop_identifier).casefold()
    if not q:
        return None
    if q in cat["crops_by_id"]:
        return cat["crops_by_id"][q]
    for crop in cat["crops_by_id"].values():
        if crop["crop_name"].casefold() == q or crop.get("name_hi", "").casefold() == q:
            return crop
    return None


def _valid_crops_for(state: str, season: str) -> list[dict[str, Any]]:
    cat = load_catalogue()
    return sorted(
        [c for c in cat["crops_by_id"].values() if season in c["valid_state_seasons"].get(state, [])],
        key=lambda x: x["crop_name"],
    )


def _normalize_fert_for_phase2(val: str) -> str:
    v = val.strip().lower()
    if not v or v == "unknown":
        return ""
    if v == "npk_complex":
        return "other"
    return v


def _normalize_fert_for_phase3(val: str) -> str:
    v = val.strip().lower()
    if not v or v == "unknown":
        return ""
    if v == "other":
        return "npk_complex"
    return v


def _extract_sowing_date(payload: dict[str, Any]) -> date | None:
    raw = payload.get("sowing_date")
    if isinstance(raw, date):
        return raw
    if isinstance(raw, str) and raw.strip():
        return date.fromisoformat(raw.strip())
    return None


def map_phase2_features(
    payload: dict[str, Any],
    crop: dict[str, Any],
    region: dict[str, Any],
    district: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """Build the Crop Success model's exact 44-feature dict (NO fabrication of missing values)."""
    sowing_dt = _extract_sowing_date(payload)
    fert_type = _normalize_fert_for_phase2(_clean_text(payload.get("fertilizer_type")))
    fert_qty = _convert_fertilizer_to_kg_ha(
        _to_float_or_none(payload.get("fertilizer_quantity")),
        _clean_text(payload.get("fertilizer_unit") or "kg/ha"),
    )
    manure_usage = _clean_text(payload.get("organic_manure_usage")).lower()
    if manure_usage not in ("yes", "no"):
        manure_usage = ""
    manure_t_ha = _convert_manure_to_t_ha(
        _to_float_or_none(payload.get("manure_quantity")),
        _clean_text(payload.get("manure_unit") or "kg/ha"),
    )
    if manure_usage == "no" and manure_t_ha is None:
        manure_t_ha = 0.0

    # Irrigation: accept either irrigation_type or irrigation_source
    irr_src = _clean_text(payload.get("irrigation_source") or payload.get("irrigation_type")).lower()
    if irr_src == "not_sure":
        irr_src = ""

    # Soil values: keep blank when unknown; NEVER infer NPK from texture
    soil_type = _clean_text(payload.get("soil_type"))
    if soil_type.lower() == "not sure":
        soil_type = ""
    reg_soil_group = _clean_text(payload.get("regional_soil_group"))
    if reg_soil_group.lower() == "not sure":
        reg_soil_group = ""

    soil_ph = _to_float_or_none(payload.get("soil_ph"))
    n_val = _to_float_or_none(payload.get("nitrogen_kg_ha"))
    p_val = _to_float_or_none(payload.get("phosphorus_kg_ha"))
    k_val = _to_float_or_none(payload.get("potassium_kg_ha"))
    oc_val = _to_float_or_none(payload.get("organic_carbon_pct"))

    # Do NOT substitute a 3-day forecast as seasonal weather.
    # Weather values are included only when explicitly provided as full-season weather.
    w = payload.get("seasonal_weather") or {}
    row: dict[str, Any] = {
        "crop_id": crop["crop_id"],
        "crop_category": crop["category"],
        "crop_cycle_type": crop["cycle_type"],
        "season": _clean_text(payload.get("season")),
        "state": region["state"],
        "region_group": region["region_group"],
        "agro_climatic_zone": region["agro_zone"],
        "soil_type": soil_type,
        "regional_soil_group": reg_soil_group,
        "irrigation_source": irr_src,
        "previous_crop": _clean_text(payload.get("previous_crop")).lower(),
        "previous_season": _clean_text(payload.get("previous_season")),
        "fertilizer_type": fert_type,
        "organic_manure_usage": manure_usage,
        "farming_method": _clean_text(payload.get("farming_method")).lower(),
        "land_preparation_method": _clean_text(payload.get("land_preparation_method")).lower(),
        "sowing_month": sowing_dt.month if sowing_dt else "",
        "sowing_day_of_year": sowing_dt.timetuple().tm_yday if sowing_dt else "",
        "latitude": _to_float_or_none(payload.get("latitude")) if payload.get("latitude") is not None else district["latitude"],
        "longitude": _to_float_or_none(payload.get("longitude")) if payload.get("longitude") is not None else district["longitude"],
        "soil_ph": "" if soil_ph is None else soil_ph,
        "soil_nitrogen_kg_ha": "" if n_val is None else n_val,
        "soil_phosphorus_kg_ha": "" if p_val is None else p_val,
        "soil_potassium_kg_ha": "" if k_val is None else k_val,
        "soil_organic_carbon_pct": "" if oc_val is None else oc_val,
        "weather_mean_temperature_c": _to_float_or_none(w.get("mean_temperature_c")) if w else "",
        "weather_max_temperature_c": _to_float_or_none(w.get("max_temperature_c")) if w else "",
        "weather_min_temperature_c": _to_float_or_none(w.get("min_temperature_c")) if w else "",
        "weather_rainfall_mm": _to_float_or_none(w.get("rainfall_mm")) if w else "",
        "weather_relative_humidity_pct": _to_float_or_none(w.get("relative_humidity_pct")) if w else "",
        "weather_solar_radiation_mj_m2_day": _to_float_or_none(w.get("solar_radiation_mj_m2_day")) if w else "",
        "weather_et0_mm": _to_float_or_none(w.get("et0_mm")) if w else "",
        "weather_wind_speed_m_s": _to_float_or_none(w.get("wind_speed_m_s")) if w else "",
        "weather_cloud_cover_pct": _to_float_or_none(w.get("cloud_cover_pct")) if w else "",
        "fertilizer_quantity_kg_ha": "" if fert_qty is None else fert_qty,
        "manure_quantity_t_ha": "" if manure_t_ha is None else manure_t_ha,
    }
    # Replace any None with ""
    for k, v in list(row.items()):
        if v is None:
            row[k] = ""

    # Derive explicit missing_* indicators
    for group_name, (cols, flag) in PHASE2_INPUT_GROUPS.items():
        row[flag] = 1.0 if all(row.get(c, "") == "" for c in cols) else 0.0

    provenance = {
        "farmer_provided": [],
        "external": [],
        "derived": ["crop_category", "crop_cycle_type", "region_group", "agro_climatic_zone"],
        "missing": [],
    }
    for label, value in (
        ("soil_type", soil_type),
        ("soil_ph", soil_ph),
        ("nitrogen_kg_ha", n_val),
        ("phosphorus_kg_ha", p_val),
        ("potassium_kg_ha", k_val),
        ("organic_carbon_pct", oc_val),
        ("irrigation_source", irr_src),
        ("fertilizer_type", fert_type),
        ("farming_method", row["farming_method"]),
        ("previous_crop", row["previous_crop"]),
    ):
        (provenance["farmer_provided"] if value not in ("", None) else provenance["missing"]).append(label)
    if payload.get("latitude") is None:
        provenance["external"].append("coordinates_district_centroid")
    else:
        provenance["farmer_provided"].append("coordinates")
    if row["missing_weather"] == 1.0:
        provenance["missing"].append("seasonal_weather")
    else:
        provenance["external"].append("seasonal_weather")
    return row, provenance


def _phase2_row_to_array(row: dict[str, Any]) -> np.ndarray:
    vec: list[Any] = []
    for col in PHASE2_CAT_FEATURES:
        val = row.get(col)
        vec.append("__MISSING__" if val in (None, "") else str(val).strip())
    for col in PHASE2_NUM_FEATURES:
        val = row.get(col)
        vec.append(float("nan") if val in (None, "") else float(val))
    for col in PHASE2_MISS_FEATURES:
        val = row.get(col)
        vec.append(0.0 if val in (None, "") else float(val))
    return np.array([vec], dtype=object)


def _explain_phase2_prediction(
    model: Any,
    row: dict[str, Any],
    base_prob: float,
    meta: dict[str, Any],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, str]]]:
    ref_num = meta.get("reference_values", {}).get("numeric_medians", {})
    ref_cat = meta.get("reference_values", {}).get("categorical_modes", {})
    ablation = meta.get("ablation_brier_delta", {})

    positives: list[dict[str, Any]] = []
    negatives: list[dict[str, Any]] = []
    missing_hints: list[dict[str, str]] = []

    for group_name, (cols, flag) in PHASE2_INPUT_GROUPS.items():
        if row[flag] == 1.0:
            # Recommend ONLY when metadata ablation supports a non-zero effect (>= 0.0005)
            delta = float(ablation.get(group_name, 0.0))
            if delta >= 0.0005 and group_name in PHASE2_MISSING_HINTS:
                missing_hints.append({"input": group_name, "message": PHASE2_MISSING_HINTS[group_name]})
            continue
        perturbed = dict(row)
        for c in cols:
            if c in ref_num:
                perturbed[c] = ref_num[c]
            elif c in ref_cat:
                perturbed[c] = ref_cat[c]
        p_ref = float(model.predict_proba(_phase2_row_to_array(perturbed))[0, 1])
        diff = round(base_prob - p_ref, 4)
        if diff > 0.01:
            positives.append({"factor": group_name, "effect": diff})
        elif diff < -0.01:
            negatives.append({"factor": group_name, "effect": diff})

    positives.sort(key=lambda x: -x["effect"])
    negatives.sort(key=lambda x: x["effect"])
    return positives[:3], negatives[:3], missing_hints


def map_phase3_features(
    payload: dict[str, Any],
    crop: dict[str, Any],
    region: dict[str, Any],
    district: dict[str, Any],
    *,
    prediction_stage: str,
    prediction_date: date,
    observation_progress_frac: float,
) -> tuple[dict[str, Any], dict[str, list[str]]]:
    """Build the Yield Prediction model's exact 56-feature dict.

    Respects prediction_stage timing rules:
      - before_sowing: weather_obs_* ALWAYS blank + weather_obs_source='missing'.
      - during_growth: uses observed weather only when explicitly supplied; never fabricates.
    NEVER includes production_tonnes or harvested_area_hectares.
    """
    sowing_dt = _extract_sowing_date(payload)
    dur_min, dur_max = crop["duration_days"]
    avg_duration = round((dur_min + dur_max) / 2)

    soil_type = _clean_text(payload.get("soil_type"))
    if soil_type.lower() == "not sure":
        soil_type = ""
    soil_ph = _to_float_or_none(payload.get("soil_ph"))
    n_val = _to_float_or_none(payload.get("nitrogen_kg_ha"))
    p_val = _to_float_or_none(payload.get("phosphorus_kg_ha"))
    k_val = _to_float_or_none(payload.get("potassium_kg_ha"))
    oc_val = _to_float_or_none(payload.get("organic_carbon_pct"))

    def soil_src(val: Any) -> str:
        return "missing" if val in (None, "") else "farmer_provided"

    # Irrigation mapping
    irr_avail = _clean_text(payload.get("irrigation_availability")).lower()
    irr_type = _clean_text(payload.get("irrigation_type") or payload.get("irrigation_source")).lower()
    if irr_type == "not_sure":
        irr_type = ""
    if not irr_avail and irr_type:
        irr_avail = "none" if irr_type == "rainfed" else "adequate"
    if irr_avail not in ("none", "limited", "adequate"):
        irr_avail = ""

    # Farming practices
    fert_type = _normalize_fert_for_phase3(_clean_text(payload.get("fertilizer_type")))
    fert_qty = _convert_fertilizer_to_kg_ha(
        _to_float_or_none(payload.get("fertilizer_quantity")),
        _clean_text(payload.get("fertilizer_unit") or "kg/ha"),
    )
    manure_usage = _clean_text(payload.get("organic_manure_usage")).lower()
    if manure_usage not in ("yes", "no"):
        manure_usage = ""
    manure_kg = _convert_manure_to_kg_ha(
        _to_float_or_none(payload.get("manure_quantity")),
        _clean_text(payload.get("manure_unit") or "kg/ha"),
    )
    if manure_usage == "no" and manure_kg is None:
        manure_kg = 0.0

    # Timing-safe weather slots: leave unavailable features missing (no 3-day-as-season fabrication!)
    obs_w = payload.get("observed_weather") if prediction_stage == "during_growth" else None
    hist_w = payload.get("historical_weather") or None
    fc_w = payload.get("forecast_weather") or None

    def w_val(src_dict: dict | None, key: str) -> Any:
        if not src_dict:
            return ""
        v = _to_float_or_none(src_dict.get(key))
        return "" if v is None else v

    hist_src = "historical" if hist_w and any(w_val(hist_w, k) != "" for k in ("rainfall_mm", "temp_avg_c")) else "missing"
    obs_src = "observed" if obs_w and any(w_val(obs_w, k) != "" for k in ("rainfall_mm", "temp_avg_c")) else "missing"
    fc_src = "forecast" if fc_w and any(w_val(fc_w, k) != "" for k in ("rainfall_mm", "temp_avg_c")) else "missing"

    if obs_src == "observed" and fc_src == "forecast":
        summary_dict = None
        overall_w_src = "observed_plus_forecast"
    elif obs_src == "observed" and hist_src == "historical":
        summary_dict = obs_w
        overall_w_src = "observed_plus_historical"
    elif obs_src == "observed":
        summary_dict = obs_w
        overall_w_src = "observed"
    elif fc_src == "forecast" and hist_src == "historical":
        summary_dict = fc_w
        overall_w_src = "historical_plus_forecast"
    elif fc_src == "forecast":
        summary_dict = fc_w
        overall_w_src = "forecast"
    elif hist_src == "historical":
        summary_dict = hist_w
        overall_w_src = "historical"
    else:
        summary_dict = None
        overall_w_src = "missing"

    row: dict[str, Any] = {
        "prediction_stage": prediction_stage,
        "crop_id": crop["crop_id"],
        "crop_name": crop["crop_name"],
        "crop_category": crop["category"],
        "state": region["state"],
        "district": district["name"],
        "agro_climatic_zone": region["agro_zone"],
        "season": _clean_text(payload.get("season")),
        "soil_type": soil_type,
        "soil_type_source": soil_src(soil_type),
        "soil_ph_source": soil_src(soil_ph),
        "nitrogen_source": soil_src(n_val),
        "phosphorus_source": soil_src(p_val),
        "potassium_source": soil_src(k_val),
        "organic_carbon_source": soil_src(oc_val),
        "weather_hist_source": hist_src,
        "weather_obs_source": obs_src,
        "weather_forecast_source": fc_src,
        "weather_data_source": overall_w_src,
        "irrigation_availability": irr_avail,
        "irrigation_type": irr_type,
        "fertilizer_type": fert_type,
        "organic_manure_usage": manure_usage,
        "farming_method": _clean_text(payload.get("farming_method")).lower(),
        "previous_crop": _clean_text(payload.get("previous_crop")).lower(),
        "observation_progress_frac": round(float(observation_progress_frac), 3),
        "crop_duration_days": avg_duration,
        "year": prediction_date.year,
        "soil_ph": "" if soil_ph is None else soil_ph,
        "nitrogen_kg_ha": "" if n_val is None else n_val,
        "phosphorus_kg_ha": "" if p_val is None else p_val,
        "potassium_kg_ha": "" if k_val is None else k_val,
        "organic_carbon": "" if oc_val is None else oc_val,
        "weather_rainfall_mm": w_val(summary_dict, "rainfall_mm"),
        "weather_temp_min_c": w_val(summary_dict, "temp_min_c"),
        "weather_temp_max_c": w_val(summary_dict, "temp_max_c"),
        "weather_temp_avg_c": w_val(summary_dict, "temp_avg_c"),
        "weather_humidity_pct": w_val(summary_dict, "humidity_pct"),
        "weather_hist_rainfall_mm": w_val(hist_w, "rainfall_mm"),
        "weather_hist_temp_min_c": w_val(hist_w, "temp_min_c"),
        "weather_hist_temp_max_c": w_val(hist_w, "temp_max_c"),
        "weather_hist_temp_avg_c": w_val(hist_w, "temp_avg_c"),
        "weather_hist_humidity_pct": w_val(hist_w, "humidity_pct"),
        "weather_obs_rainfall_mm": w_val(obs_w, "rainfall_mm"),
        "weather_obs_temp_min_c": w_val(obs_w, "temp_min_c"),
        "weather_obs_temp_max_c": w_val(obs_w, "temp_max_c"),
        "weather_obs_temp_avg_c": w_val(obs_w, "temp_avg_c"),
        "weather_obs_humidity_pct": w_val(obs_w, "humidity_pct"),
        "weather_forecast_rainfall_mm": w_val(fc_w, "rainfall_mm"),
        "weather_forecast_temp_min_c": w_val(fc_w, "temp_min_c"),
        "weather_forecast_temp_max_c": w_val(fc_w, "temp_max_c"),
        "weather_forecast_temp_avg_c": w_val(fc_w, "temp_avg_c"),
        "weather_forecast_humidity_pct": w_val(fc_w, "humidity_pct"),
        "fertilizer_quantity_kg_ha": "" if fert_qty is None else fert_qty,
        "organic_manure_quantity_kg_ha": "" if manure_kg is None else manure_kg,
        "sowing_month": sowing_dt.month if sowing_dt else "",
    }
    provenance = {
        "farmer_provided": [],
        "external": [],
        "derived": ["crop_category", "crop_duration_days", "agro_climatic_zone", "observation_progress_frac"],
        "missing": [],
    }
    for label, value in (
        ("soil_type", soil_type), ("soil_ph", soil_ph), ("nitrogen_kg_ha", n_val),
        ("phosphorus_kg_ha", p_val), ("potassium_kg_ha", k_val), ("organic_carbon", oc_val),
        ("irrigation_availability", irr_avail), ("irrigation_type", irr_type),
        ("fertilizer_type", fert_type), ("farming_method", row["farming_method"]),
        ("previous_crop", row["previous_crop"]),
    ):
        (provenance["farmer_provided"] if value not in ("", None) else provenance["missing"]).append(label)
    if overall_w_src == "missing":
        provenance["missing"].append("seasonal_weather")
    else:
        provenance["external"].append(f"weather:{overall_w_src}")
    return row, provenance


def _phase3_row_to_array(row: dict[str, Any]) -> np.ndarray:
    vec: list[Any] = []
    for col in PHASE3_CAT_FEATURES:
        val = row.get(col)
        vec.append("__MISSING__" if val in (None, "") else str(val).strip())
    for col in PHASE3_NUM_FEATURES:
        val = row.get(col)
        vec.append(float("nan") if val in (None, "") else float(val))
    return np.array([vec], dtype=object)


def recommend_crops(payload: dict[str, Any]) -> dict[str, Any]:
    """Run the Crop Success model ONLY to rank supported crops for (state, district, season)."""
    region, district = _resolve_location(payload.get("state", ""), payload.get("district", ""), payload.get("season", ""))
    candidates = _valid_crops_for(region["state"], _clean_text(payload.get("season")))
    if not candidates:
        return {
            "status": "no_supported_crops",
            "model_used": "phase2_crop_success",
            "state": region["state"],
            "district": district["name"],
            "season": _clean_text(payload.get("season")),
            "total_supported_crops": 0,
            "recommendations": [],
            "disclaimer": SYNTHETIC_DISCLAIMER,
            "message": "Predictions are unavailable because no supported crops match this state and season.",
        }

    model, meta = load_phase2_bundle()
    items: list[dict[str, Any]] = []
    sample_provenance: dict[str, list[str]] = {}

    for crop in candidates:
        p2_row, prov = map_phase2_features(payload, crop, region, district)
        sample_provenance = prov
        prob = float(model.predict_proba(_phase2_row_to_array(p2_row))[0, 1])
        prob_rounded = round(prob, 4)
        positives, negatives, hints = _explain_phase2_prediction(model, p2_row, prob_rounded, meta)
        items.append({
            "crop_id": crop["crop_id"],
            "crop_name": crop["crop_name"],
            "name_hi": crop.get("name_hi", crop["crop_name"]),
            "crop_category": crop["category"],
            "cycle_type": crop["cycle_type"],
            "productive_harvest_likelihood": prob_rounded,
            "productive_harvest_likelihood_pct": round(prob_rounded * 100.0, 1),
            "label": "Model-estimated productive-harvest likelihood",
            "top_positive_factors": positives,
            "top_negative_factors": negatives,
            "missing_optional_inputs": hints,
        })

    # Rank descending and detect exact ties clearly (do not invent artificial tie-breakers)
    items.sort(key=lambda x: (-x["productive_harvest_likelihood_pct"], x["crop_name"]))
    prev_pct: float | None = None
    rank = 0
    for idx, item in enumerate(items, start=1):
        if prev_pct is None or item["productive_harvest_likelihood_pct"] != prev_pct:
            rank = idx
            prev_pct = item["productive_harvest_likelihood_pct"]
        item["rank"] = rank
        item["is_tied"] = False

    rank_counts: dict[int, int] = {}
    for item in items:
        rank_counts[item["rank"]] = rank_counts.get(item["rank"], 0) + 1
    for item in items:
        item["is_tied"] = rank_counts[item["rank"]] > 1

    return {
        "status": "ok",
        "model_used": "phase2_crop_success",
        "model_algorithm": meta.get("best_model_name", "gradient_boosting"),
        "state": region["state"],
        "district": district["name"],
        "agro_climatic_zone": region["agro_zone"],
        "season": _clean_text(payload.get("season")),
        "total_supported_crops": len(items),
        "recommendations": items,
        "provenance": sample_provenance,
        "disclaimer": SYNTHETIC_DISCLAIMER,
    }


def evaluate_crop(payload: dict[str, Any]) -> dict[str, Any]:
    """Run the Crop Success and Yield Prediction models independently for a selected crop."""
    region, district = _resolve_location(payload.get("state", ""), payload.get("district", ""), payload.get("season", ""))
    season = _clean_text(payload.get("season"))
    crop_input = _clean_text(payload.get("crop_id") or payload.get("crop_name") or "")
    crop = _resolve_crop(crop_input)
    if crop is None:
        raise UnsupportedCombinationError(f"Crop '{crop_input}' is not supported by the trained models.")
    if season not in crop["valid_state_seasons"].get(region["state"], []):
        raise UnsupportedCombinationError(
            f"Crop '{crop['crop_name']}' is not supported for {region['state']} in {season}."
        )

    prediction_stage = _clean_text(payload.get("prediction_stage") or "before_sowing")
    if prediction_stage not in ("before_sowing", "during_growth"):
        raise UnsupportedCombinationError(f"Invalid prediction_stage: '{prediction_stage}'.")

    today = date.today()
    sowing_dt = _extract_sowing_date(payload)
    land_area_ha = _to_float_or_none(payload.get("land_area"))
    if land_area_ha is not None and land_area_ha <= 0:
        land_area_ha = None

    # Validate sowing_date if provided (reject future dates)
    if sowing_dt is not None and sowing_dt > today:
        raise UnsupportedCombinationError("Sowing date cannot be in the future.")

    dur_min, dur_max = crop["duration_days"]
    avg_duration = round((dur_min + dur_max) / 2)

    # ---- Independent Crop Success model execution ----
    phase2_result: dict[str, Any]
    p2_prov: dict[str, list[str]] = {"farmer_provided": [], "external": [], "derived": [], "missing": []}
    try:
        p2_model, p2_meta = load_phase2_bundle()
        p2_row, p2_prov = map_phase2_features(payload, crop, region, district)
        prob = round(float(p2_model.predict_proba(_phase2_row_to_array(p2_row))[0, 1]), 4)
        positives, negatives, hints = _explain_phase2_prediction(p2_model, p2_row, prob, p2_meta)
        phase2_result = {
            "status": "available",
            "model_used": "phase2_crop_success",
            "model_algorithm": p2_meta.get("best_model_name", "gradient_boosting"),
            "label": "Model-estimated productive-harvest likelihood",
            "productive_harvest_likelihood": prob,
            "productive_harvest_likelihood_pct": round(prob * 100.0, 1),
            "top_positive_factors": positives,
            "top_negative_factors": negatives,
            "missing_optional_inputs": hints,
            "disclaimer": SYNTHETIC_DISCLAIMER,
        }
    except ModelArtifactUnavailable as exc:
        phase2_result = {
            "status": "unavailable",
            "reason_code": "model_unavailable",
            "message": str(exc),
        }
    except Exception:
        phase2_result = {
            "status": "unavailable",
            "reason_code": "prediction_error",
            "message": "Productive-harvest assessment could not be generated.",
        }

    # ---- Independent Yield Prediction model execution ----
    phase3_result: dict[str, Any]
    p3_prov: dict[str, list[str]] = {"farmer_provided": [], "external": [], "derived": [], "missing": []}
    elapsed_days: int | None = None
    obs_progress = 0.0

    if prediction_stage == "during_growth" and sowing_dt is None:
        phase3_result = {
            "status": "unavailable",
            "reason_code": "sowing_date_required",
            "message": "Yield Prediction Unavailable — sowing date required.",
            "prediction_stage": prediction_stage,
            "estimated_yield_t_ha": None,
            "estimated_total_production_tonnes": None,
        }
    else:
        if prediction_stage == "during_growth" and sowing_dt is not None:
            elapsed_days = max(0, (today - sowing_dt).days)
            obs_progress = max(0.0, min(1.0, elapsed_days / max(1, avg_duration)))
        try:
            p3_model, p3_meta = load_phase3_bundle()
            p3_row, p3_prov = map_phase3_features(
                payload, crop, region, district,
                prediction_stage=prediction_stage,
                prediction_date=today,
                observation_progress_frac=obs_progress,
            )
            pred_yield = round(max(0.0, float(p3_model.predict(_phase3_row_to_array(p3_row))[0])), 3)
            total_prod = round(pred_yield * land_area_ha, 3) if land_area_ha is not None else None
            phase3_result = {
                "status": "available",
                "model_used": "phase3_yield_prediction",
                "model_algorithm": p3_meta.get("best_model_name", "gradient_boosting_log1p"),
                "prediction_stage": prediction_stage,
                "estimated_yield_t_ha": pred_yield,
                "unit": "tonnes/hectare",
                "elapsed_growing_days": elapsed_days,
                "crop_duration_days_avg": avg_duration,
                "observation_progress_frac": round(obs_progress, 3),
                "weather_data_source": p3_row["weather_data_source"],
                "land_area_ha": land_area_ha,
                "estimated_total_production_tonnes": total_prod,
                "total_production_note": (
                    "Calculated value: Predicted Yield (t/ha) × Land Area (ha)."
                    if total_prod is not None else None
                ),
                "disclaimer": SYNTHETIC_DISCLAIMER,
            }
        except ModelArtifactUnavailable as exc:
            phase3_result = {
                "status": "unavailable",
                "reason_code": "model_unavailable",
                "message": f"Yield Prediction Unavailable — {exc}",
                "prediction_stage": prediction_stage,
                "estimated_yield_t_ha": None,
                "estimated_total_production_tonnes": None,
            }
        except Exception:
            phase3_result = {
                "status": "unavailable",
                "reason_code": "prediction_error",
                "message": "Yield Prediction Unavailable — prediction could not be generated.",
                "prediction_stage": prediction_stage,
                "estimated_yield_t_ha": None,
                "estimated_total_production_tonnes": None,
            }

    return {
        "crop": {
            "crop_id": crop["crop_id"],
            "crop_name": crop["crop_name"],
            "name_hi": crop.get("name_hi", crop["crop_name"]),
            "crop_category": crop["category"],
            "cycle_type": crop["cycle_type"],
            "duration_days_min": dur_min,
            "duration_days_max": dur_max,
            "duration_days_avg": avg_duration,
        },
        "location": {
            "state": region["state"],
            "district": district["name"],
            "agro_climatic_zone": region["agro_zone"],
            "season": season,
        },
        "prediction_stage": prediction_stage,
        "phase2_success": phase2_result,
        "phase3_yield": phase3_result,
        "provenance": {
            "farmer_provided": sorted(set(p2_prov["farmer_provided"] + p3_prov["farmer_provided"])),
            "external": sorted(set(p2_prov["external"] + p3_prov["external"])),
            "derived": sorted(set(p2_prov["derived"] + p3_prov["derived"])),
            "missing_optional": sorted(set(p2_prov["missing"] + p3_prov["missing"])),
        },
        "disclaimer": SYNTHETIC_DISCLAIMER,
    }
