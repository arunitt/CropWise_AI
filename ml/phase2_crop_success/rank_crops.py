"""Multi-crop productive-harvest ranking using the saved Crop Success calibrated model.

SYNTHETIC EXPERIMENTAL MODEL — probabilities come directly from the trained
scikit-learn model trained on data/synthetic_india_v1/synthetic_india_dataset.csv.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import joblib
import numpy as np

from feature_config import (
    CROP_PROFILES_PATH,
    INPUT_GROUPS,
    rows_to_feature_matrix,
)

HERE = Path(__file__).resolve().parent
ARTIFACTS_DIR = HERE / "artifacts"
RESULTS_DIR = HERE / "results"
REGIONS_PATH = Path(__file__).resolve().parents[2] / "data" / "synthetic_india_v1" / "region_profiles.json"


def _load_bundle() -> tuple[Any, dict[str, Any], dict[str, Any], dict[str, Any]]:
    model = joblib.load(ARTIFACTS_DIR / "best_model_calibrated.joblib")
    metadata = json.loads((ARTIFACTS_DIR / "model_metadata.json").read_text(encoding="utf-8"))
    crops = json.loads(CROP_PROFILES_PATH.read_text(encoding="utf-8"))["crops"]
    regions = {r["state"]: r for r in json.loads(REGIONS_PATH.read_text(encoding="utf-8"))["regions"]}
    return model, metadata, {c["crop_id"]: c for c in crops}, regions


def _build_candidate_row(farm: dict[str, Any], crop: dict[str, Any], region: dict[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {
        "crop_id": crop["crop_id"],
        "crop_category": crop["category"],
        "crop_cycle_type": crop["cycle_type"],
        "season": farm["season"],
        "state": region["state"],
        "region_group": region["region_group"],
        "agro_climatic_zone": region["agro_zone"],
        "sowing_month": farm.get("sowing_month", ""),
        "sowing_day_of_year": farm.get("sowing_day_of_year", ""),
        "latitude": farm.get("latitude", region["districts"][0][1]),
        "longitude": farm.get("longitude", region["districts"][0][2]),
        "soil_type": farm.get("soil_type", ""),
        "regional_soil_group": farm.get("regional_soil_group", ""),
        "soil_ph": farm.get("soil_ph", ""),
        "soil_nitrogen_kg_ha": farm.get("soil_nitrogen_kg_ha", ""),
        "soil_phosphorus_kg_ha": farm.get("soil_phosphorus_kg_ha", ""),
        "soil_potassium_kg_ha": farm.get("soil_potassium_kg_ha", ""),
        "soil_organic_carbon_pct": farm.get("soil_organic_carbon_pct", ""),
        "weather_mean_temperature_c": farm.get("weather_mean_temperature_c", ""),
        "weather_max_temperature_c": farm.get("weather_max_temperature_c", ""),
        "weather_min_temperature_c": farm.get("weather_min_temperature_c", ""),
        "weather_rainfall_mm": farm.get("weather_rainfall_mm", ""),
        "weather_relative_humidity_pct": farm.get("weather_relative_humidity_pct", ""),
        "weather_solar_radiation_mj_m2_day": farm.get("weather_solar_radiation_mj_m2_day", ""),
        "weather_et0_mm": farm.get("weather_et0_mm", ""),
        "weather_wind_speed_m_s": farm.get("weather_wind_speed_m_s", ""),
        "weather_cloud_cover_pct": farm.get("weather_cloud_cover_pct", ""),
        "irrigation_source": farm.get("irrigation_source", ""),
        "previous_crop": farm.get("previous_crop", ""),
        "previous_season": farm.get("previous_season", ""),
        "fertilizer_type": farm.get("fertilizer_type", ""),
        "fertilizer_quantity_kg_ha": farm.get("fertilizer_quantity_kg_ha", ""),
        "organic_manure_usage": farm.get("organic_manure_usage", ""),
        "manure_quantity_t_ha": farm.get("manure_quantity_t_ha", ""),
        "farming_method": farm.get("farming_method", ""),
        "land_preparation_method": farm.get("land_preparation_method", ""),
    }
    # Derive missing_* indicators automatically from actual supplied inputs
    for group_name, spec in INPUT_GROUPS.items():
        flag = spec["flag"][0]
        all_missing = all(row.get(c) in (None, "") for c in spec["cols"])
        row[flag] = "1" if all_missing else "0"
    return row


def _explain_row(model: Any, row: dict[str, Any], base_prob: float, metadata: dict[str, Any]) -> tuple[list[dict[str, Any]], list[str]]:
    """Compute real group-level perturbation effects and list materially missing inputs."""
    ref_num = metadata["reference_values"]["numeric_medians"]
    ref_cat = metadata["reference_values"]["categorical_modes"]
    ablation_deltas = metadata.get("ablation_brier_delta", {})

    contributions: list[dict[str, Any]] = []
    missing_material: list[str] = []

    for group_name, spec in INPUT_GROUPS.items():
        flag = spec["flag"][0]
        if row[flag] == "1":
            if ablation_deltas.get(group_name, 0.0) >= 0.002:
                missing_material.append(group_name)
            continue
        perturbed = dict(row)
        for col in spec["cols"]:
            if col in ref_num:
                perturbed[col] = ref_num[col]
            elif col in ref_cat:
                perturbed[col] = ref_cat[col]
        p_ref = float(model.predict_proba(np.array(rows_to_feature_matrix([perturbed]), dtype=object))[0, 1])
        delta = round(base_prob - p_ref, 4)
        contributions.append({"group": group_name, "prob_effect_vs_median": delta})

    contributions.sort(key=lambda x: -abs(x["prob_effect_vs_median"]))
    return contributions, missing_material


def rank_candidate_crops(farm: dict[str, Any], top_k: int = 10) -> dict[str, Any]:
    """Evaluate and rank every supported crop valid for (state, season)."""
    model, metadata, crops_by_id, regions_by_state = _load_bundle()
    state = farm["state"]
    season = farm["season"]
    if state not in regions_by_state:
        raise ValueError(f"Unsupported state: {state}")
    region = regions_by_state[state]

    candidates = [
        crop for crop in crops_by_id.values()
        if season in crop["valid_state_seasons"].get(state, [])
    ]
    if not candidates:
        return {"state": state, "season": season, "ranked_crops": [], "note": "No supported crops for this state and season."}

    rows = [_build_candidate_row(farm, crop, region) for crop in candidates]
    probs = model.predict_proba(np.array(rows_to_feature_matrix(rows), dtype=object))[:, 1]

    ranked = []
    for crop, row, prob in zip(candidates, rows, probs):
        p = round(float(prob), 4)
        contribs, missing_inputs = _explain_row(model, row, p, metadata)
        ranked.append({
            "crop_id": crop["crop_id"],
            "crop_name": crop["crop_name"],
            "crop_category": crop["category"],
            "success_probability": p,
            "success_probability_pct": round(p * 100.0, 1),
            "top_positive_factors": [c for c in contribs if c["prob_effect_vs_median"] > 0.01][:3],
            "top_negative_factors": [c for c in contribs if c["prob_effect_vs_median"] < -0.01][:3],
            "missing_material_inputs": missing_inputs,
        })

    ranked.sort(key=lambda x: -x["success_probability"])
    for idx, item in enumerate(ranked, start=1):
        item["rank"] = idx

    return {
        "disclaimer": "SYNTHETIC EXPERIMENTAL MODEL — probabilities come from the saved Crop Success classifier trained on synthetic data, not real farm outcomes.",
        "model": metadata["best_model_name"],
        "calibration_method": metadata["selected_calibration_method"],
        "state": state,
        "season": season,
        "candidates_evaluated": len(ranked),
        "ranked_crops": ranked[:top_k],
    }


def main() -> int:
    # Real demonstration run on Rajasthan / Rabi with partial missing soil test (no invented percentages!)
    example_farm = {
        "state": "Rajasthan",
        "season": "Rabi",
        "sowing_month": 11,
        "sowing_day_of_year": 315,
        "latitude": 26.9124,
        "longitude": 75.7873,
        "soil_type": "Loam",
        "regional_soil_group": "Alluvial",
        "soil_ph": 7.4,
        # NPK & organic carbon intentionally left missing to showcase missing-input handling
        "weather_mean_temperature_c": 18.2,
        "weather_max_temperature_c": 25.0,
        "weather_min_temperature_c": 11.4,
        "weather_rainfall_mm": 65.0,
        "weather_relative_humidity_pct": 52.0,
        "weather_solar_radiation_mj_m2_day": 17.5,
        "weather_et0_mm": 430.0,
        "weather_wind_speed_m_s": 2.1,
        "weather_cloud_cover_pct": 18.0,
        "irrigation_source": "well",
        "fertilizer_type": "dap",
        "fertilizer_quantity_kg_ha": 110.0,
        "organic_manure_usage": "no",
        "manure_quantity_t_ha": 0.0,
        "farming_method": "conventional",
        "land_preparation_method": "ploughing",
    }
    output = rank_candidate_crops(example_farm, top_k=10)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    (RESULTS_DIR / "ranking_example.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
