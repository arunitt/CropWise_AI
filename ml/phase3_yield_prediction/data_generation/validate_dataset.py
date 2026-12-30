"""Comprehensive validation for the Yield Prediction model paired synthetic yield dataset."""

from __future__ import annotations

import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

PHASE3_ROOT = Path(__file__).resolve().parents[1]
if str(PHASE3_ROOT) not in sys.path:
    sys.path.insert(0, str(PHASE3_ROOT))

from config.feature_config import (
    CROP_PROFILES_PATH,
    DATASET_COLUMNS,
    DATASET_PATH,
    EXPECTED_COMBOS,
    EXPECTED_CROPS,
    EXPECTED_RECORDS,
    EXPECTED_SCENARIOS,
    EXPECTED_STATES_UTS,
    REGION_PROFILES_PATH,
    REPORTS_DIR,
    load_dataset_rows,
)


def fnum(val: str) -> float | None:
    if val == "":
        return None
    x = float(val)
    if not math.isfinite(x):
        raise ValueError(f"Non-finite number: {val}")
    return x


def main() -> int:
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    crops = {c["crop_id"]: c for c in json.loads(CROP_PROFILES_PATH.read_text(encoding="utf-8"))["crops"]}
    regions = {r["state"]: r for r in json.loads(REGION_PROFILES_PATH.read_text(encoding="utf-8"))["regions"]}
    rows = load_dataset_rows(DATASET_PATH)

    errors: list[str] = []
    if not rows:
        raise RuntimeError("Dataset is empty.")
    if list(rows[0].keys()) != DATASET_COLUMNS:
        errors.append("CSV columns do not match DATASET_COLUMNS exactly.")
    if "variety" in rows[0]:
        errors.append("Forbidden 'variety' column found.")

    by_scenario: dict[str, list[dict[str, str]]] = defaultdict(list)
    unique_keys = set()
    invalid_combos = 0
    invalid_districts = 0
    target_formula_errors = 0
    before_obs_leak_errors = 0
    soil_source_errors = 0
    synthetic_flag_errors = 0
    yield_bounds_errors = 0
    temp_order_errors = 0

    for r in rows:
        by_scenario[r["scenario_id"]].append(r)
        if r["is_synthetic"] != "True" or r["record_status"] != "SYNTHETIC_PAIRED_SIMULATION":
            synthetic_flag_errors += 1

        cid, state, season, dist = r["crop_id"], r["state"], r["season"], r["district"]
        if cid not in crops or state not in regions or season not in crops[cid]["valid_state_seasons"].get(state, []):
            invalid_combos += 1
        valid_dists = {d[0] for d in regions.get(state, {}).get("districts", [])}
        if dist not in valid_dists:
            invalid_districts += 1

        area = fnum(r["harvested_area_hectares"])
        prod = fnum(r["production_tonnes"])
        yld = fnum(r["yield_tonnes_per_hectare"])
        if area is None or prod is None or yld is None or area <= 0 or prod < 0 or yld < 0:
            target_formula_errors += 1
        elif abs((prod / area) - yld) > 0.002:
            target_formula_errors += 1

        att = crops[cid]["attainable_yield_t_ha"]
        if yld is not None and not (0.0 <= yld <= att * 1.15):
            yield_bounds_errors += 1

        # Timing integrity: before_sowing MUST have NO observed weather
        if r["prediction_stage"] == "before_sowing":
            if r["weather_obs_source"] != "missing" or any(
                r[k] != "" for k in (
                    "weather_obs_rainfall_mm", "weather_obs_temp_min_c",
                    "weather_obs_temp_max_c", "weather_obs_temp_avg_c", "weather_obs_humidity_pct",
                )
            ):
                before_obs_leak_errors += 1
            if float(r["observation_progress_frac"]) != 0.0:
                before_obs_leak_errors += 1
        elif r["prediction_stage"] == "during_growth":
            prog = float(r["observation_progress_frac"])
            if not (0.25 <= prog <= 0.80):
                errors.append(f"Unexpected during_growth progress_frac={prog}")
        else:
            errors.append(f"Invalid prediction_stage={r['prediction_stage']}")

        # Temperature ordering checks wherever present
        for prefix in ("weather_", "weather_hist_", "weather_obs_", "weather_forecast_"):
            tmin = fnum(r[f"{prefix}temp_min_c"])
            tavg = fnum(r[f"{prefix}temp_avg_c"])
            tmax = fnum(r[f"{prefix}temp_max_c"])
            if all(v is not None for v in (tmin, tavg, tmax)):
                if not (tmin <= tavg <= tmax):
                    temp_order_errors += 1

        # Soil source metadata consistency
        for val_col, src_col in (
            ("soil_type", "soil_type_source"),
            ("soil_ph", "soil_ph_source"),
            ("nitrogen_kg_ha", "nitrogen_source"),
            ("phosphorus_kg_ha", "phosphorus_source"),
            ("potassium_kg_ha", "potassium_source"),
            ("organic_carbon", "organic_carbon_source"),
        ):
            src = r[src_col]
            if src not in ("farmer_provided", "external_location_data", "missing"):
                soil_source_errors += 1
            if (src == "missing") != (r[val_col] == ""):
                soil_source_errors += 1

    # Pairing checks
    pairing_errors = 0
    yield_pair_errors = 0
    for sid, group in by_scenario.items():
        if len(group) != 2:
            pairing_errors += 1
            continue
        stages = {g["prediction_stage"] for g in group}
        if stages != {"before_sowing", "during_growth"}:
            pairing_errors += 1
        if group[0]["yield_tonnes_per_hectare"] != group[1]["yield_tonnes_per_hectare"]:
            yield_pair_errors += 1
        unique_keys.add((group[0]["crop_id"], group[0]["district"], group[0]["season"], int(group[0]["year"])))

    # Missingness rates
    missing_rates = {
        col: round(sum(1 for r in rows if r[col] == "") / len(rows) * 100.0, 2)
        for col in (
            "soil_type", "soil_ph", "nitrogen_kg_ha", "phosphorus_kg_ha", "potassium_kg_ha",
            "organic_carbon", "weather_rainfall_mm", "weather_hist_rainfall_mm",
            "weather_obs_rainfall_mm", "weather_forecast_rainfall_mm",
            "irrigation_availability", "fertilizer_type", "organic_manure_usage",
            "farming_method", "sowing_date", "previous_crop",
        )
    }

    summary = {
        "total_records": len(rows),
        "unique_scenarios": len(by_scenario),
        "unique_crop_district_season_year_tuples": len(unique_keys),
        "crops_covered": len({r["crop_id"] for r in rows}),
        "states_uts_covered": len({r["state"] for r in rows}),
        "combos_covered": len({(r["crop_id"], r["state"], r["season"]) for r in rows}),
        "districts_covered": len({(r["state"], r["district"]) for r in rows}),
        "stage_counts": dict(Counter(r["prediction_stage"] for r in rows)),
        "soil_ph_source_counts": dict(Counter(r["soil_ph_source"] for r in rows)),
        "weather_source_by_stage": {
            st: dict(Counter(r["weather_data_source"] for r in rows if r["prediction_stage"] == st))
            for st in ("before_sowing", "during_growth")
        },
        "missing_rates_pct": missing_rates,
        "errors": {
            "pairing_errors": pairing_errors,
            "yield_pair_errors": yield_pair_errors,
            "invalid_combos": invalid_combos,
            "invalid_districts": invalid_districts,
            "target_formula_errors": target_formula_errors,
            "yield_bounds_errors": yield_bounds_errors,
            "before_obs_leak_errors": before_obs_leak_errors,
            "temp_order_errors": temp_order_errors,
            "soil_source_errors": soil_source_errors,
            "synthetic_flag_errors": synthetic_flag_errors,
            "schema_errors": errors,
        },
    }

    summary["passed"] = (
        len(rows) == EXPECTED_RECORDS
        and len(by_scenario) == EXPECTED_SCENARIOS
        and len(unique_keys) == EXPECTED_SCENARIOS
        and summary["crops_covered"] == EXPECTED_CROPS
        and summary["states_uts_covered"] == EXPECTED_STATES_UTS
        and summary["combos_covered"] == EXPECTED_COMBOS
        and not errors
        and all(v == 0 for k, v in summary["errors"].items() if k != "schema_errors")
    )

    out_path = REPORTS_DIR / "dataset_validation.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    return 0 if summary["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
