"""Yield Prediction model Paired-Record Synthetic Yield Dataset Generator.

Reuses the exact 50 crop species and 746 supported crop-state-season combinations
from data/synthetic_india_v1/crop_profiles.json and region_profiles.json.

Produces:
  - Exactly 5,000 unique underlying scenarios (crop x district x season x year)
  - Exactly 10,000 records (5,000 before_sowing + 5,000 during_growth)
  - Paired via scenario_id with identical yield_tonnes_per_hectare = production / area
  - Timing-safe weather (historical/forecast before sowing; observed/forecast during growth)
  - Soil source priority: farmer_provided -> external_location_data -> missing
  - Realistic unobserved noise so ML performance is realistic, not artificially perfect.

Pure Python stdlib (no pandas/numpy dependency).
SYNTHETIC DATA ONLY — NOT real farm observations.
"""

from __future__ import annotations

import json
import math
import random
import sys
from collections import Counter
from datetime import date, timedelta
from pathlib import Path
from typing import Any
import csv

PHASE3_ROOT = Path(__file__).resolve().parents[1]
if str(PHASE3_ROOT) not in sys.path:
    sys.path.insert(0, str(PHASE3_ROOT))

from config.feature_config import (
    CROP_PROFILES_PATH,
    DATA_DIR,
    DATASET_COLUMNS,
    DATASET_PATH,
    EXPECTED_COMBOS,
    EXPECTED_CROPS,
    EXPECTED_SCENARIOS,
    EXPECTED_STATES_UTS,
    RANDOM_SEED,
    REGION_PROFILES_PATH,
    SIMULATION_VERSION,
)

YEARS = list(range(2016, 2026))
SEASON_SOWING_WINDOWS = {
    "Kharif": (6, 1, 7, 31),
    "Rabi": (10, 15, 12, 10),
    "Zaid": (2, 20, 4, 5),
    "Perennial": (1, 15, 8, 15),
}
TEXTURE_WHC = {
    "Sandy": 0.68, "Loamy Sand": 0.78, "Sandy Loam": 0.89,
    "Loam": 1.00, "Silt Loam": 1.04, "Clay Loam": 1.07, "Clay": 1.09,
}
TEXTURE_DRAINAGE = {
    "Sandy": 1.24, "Loamy Sand": 1.16, "Sandy Loam": 1.07,
    "Loam": 1.00, "Silt Loam": 0.91, "Clay Loam": 0.80, "Clay": 0.68,
}
FERTILIZER_CONTENT = {
    "urea": (0.46, 0.00, 0.00),
    "dap": (0.18, 0.20, 0.00),
    "mop": (0.00, 0.00, 0.50),
    "organic": (0.012, 0.005, 0.010),
    "npk_complex": (0.19, 0.08, 0.16),
    "none": (0.0, 0.0, 0.0),
}
LEGUME_CROPS = {"chickpea", "pigeonpea", "mungbean", "black_gram", "lentil", "soybean", "groundnut"}


def clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


def trap_response(value: float, opt: list[float], tol: list[float], crit: list[float], floor: float = 0.12) -> float:
    o_lo, o_hi = opt
    t_lo, t_hi = tol
    c_lo, c_hi = crit
    if o_lo <= value <= o_hi:
        return 1.0
    if t_lo <= value < o_lo:
        return 0.70 + 0.30 * (value - t_lo) / max(1e-6, o_lo - t_lo)
    if o_hi < value <= t_hi:
        return 0.70 + 0.30 * (t_hi - value) / max(1e-6, t_hi - o_hi)
    if c_lo <= value < t_lo:
        return floor + (0.70 - floor) * ((value - c_lo) / max(1e-6, t_lo - c_lo)) ** 1.25
    if t_hi < value <= c_hi:
        return floor + (0.70 - floor) * ((c_hi - value) / max(1e-6, c_hi - t_hi)) ** 1.25
    return floor * 0.65


def load_catalogue() -> tuple[list[dict[str, Any]], dict[str, dict[str, Any]], list[tuple[dict[str, Any], str, str]]]:
    if not CROP_PROFILES_PATH.exists():
        raise FileNotFoundError(f"Missing Crop Success crop catalogue: {CROP_PROFILES_PATH}")
    if not REGION_PROFILES_PATH.exists():
        raise FileNotFoundError(f"Missing Crop Success region profiles: {REGION_PROFILES_PATH}")

    crops = json.loads(CROP_PROFILES_PATH.read_text(encoding="utf-8"))["crops"]
    regions = {r["state"]: r for r in json.loads(REGION_PROFILES_PATH.read_text(encoding="utf-8"))["regions"]}

    combos: list[tuple[dict[str, Any], str, str]] = []
    for crop in crops:
        for state, seasons in crop["valid_state_seasons"].items():
            if state not in regions:
                raise ValueError(f"Unknown state {state} in crop {crop['crop_id']}")
            for season in seasons:
                if season not in regions[state]["seasons"]:
                    raise ValueError(f"Unknown season {season} for state {state}")
                combos.append((crop, state, season))

    if len(crops) != EXPECTED_CROPS:
        raise ValueError(f"Expected {EXPECTED_CROPS} crops, found {len(crops)}")
    if len(regions) != EXPECTED_STATES_UTS:
        raise ValueError(f"Expected {EXPECTED_STATES_UTS} states/UTs, found {len(regions)}")
    if len(combos) != EXPECTED_COMBOS:
        raise ValueError(f"Expected {EXPECTED_COMBOS} combinations, found {len(combos)}")
    return crops, regions, combos


def sample_sowing_date(rng: random.Random, season: str, year: int) -> date:
    sm, sd, em, ed = SEASON_SOWING_WINDOWS[season]
    start = date(year, sm, sd)
    end = date(year, em, ed)
    if end < start:
        end = date(year + 1, em, ed)
    span = max(1, (end - start).days)
    offset = rng.randint(-12, span + 20)
    return start + timedelta(days=offset)


def compute_latent_yield(
    rng: random.Random,
    crop: dict[str, Any],
    region: dict[str, Any],
    season: str,
    soil_type: str,
    soil_ph: float,
    n_kg: float,
    p_kg: float,
    k_kg: float,
    oc_pct: float,
    irr_avail: str,
    fert_type: str,
    fert_qty: float,
    manure_qty: float,
    farming_method: str,
    prev_crop: str,
    realized_rain_mm: float,
    realized_temp_avg: float,
    realized_temp_max: float,
    realized_temp_min: float,
    realized_humidity: float,
    sowing_delay_days: float,
) -> tuple[float, float, float]:
    """Compute synthetic actual yield (t/ha), harvested_area (ha), and production (t).

    Includes realistic unobserved noise (pests, micro-climate, cultivar genetics,
    harvest losses) so test R² is realistic and not artificially 1.00.
    """
    f_temp = trap_response(realized_temp_avg, crop["temp_opt"], crop["temp_tol"], crop["temp_crit"])
    if realized_temp_max > crop["heat_stress_c"]:
        f_temp *= math.exp(-0.06 * ((realized_temp_max - crop["heat_stress_c"]) ** 1.2))
    frost_limit = 2.0 if crop["frost_sensitive"] else -3.5
    if realized_temp_min < frost_limit:
        f_temp *= math.exp(-0.18 * (frost_limit - realized_temp_min))
    f_temp = clamp(f_temp, 0.08, 1.0)

    # Water response with FAO-33 Ky & irrigation buffer
    whc = TEXTURE_WHC[soil_type]
    drain = TEXTURE_DRAINAGE[soil_type]
    eff_rain = realized_rain_mm * clamp(0.74 * (0.85 + 0.15 * whc), 0.55, 0.90)
    water_gap = max(0.0, crop["water_req_mm"] - eff_rain)
    if irr_avail == "adequate":
        irr_supply = water_gap * rng.uniform(0.88, 1.08)
    elif irr_avail == "limited":
        irr_supply = water_gap * rng.uniform(0.35, 0.72)
    else:
        irr_supply = 0.0
    avail_water = eff_rain + irr_supply
    w_ratio = avail_water / max(1.0, crop["water_req_mm"])
    if w_ratio < 1.0:
        f_water = clamp(1.0 - crop["ky"] * ((1.0 - w_ratio) ** 1.05), 0.10, 1.0)
    elif w_ratio > 1.28:
        penalty = crop["waterlogging_sens"] * (1.1 / drain) * ((w_ratio - 1.28) ** 1.15) * 0.50
        f_water = clamp(1.0 - penalty, 0.18, 1.0)
    else:
        f_water = 1.0

    # Humidity
    f_hum = trap_response(
        realized_humidity, crop["humidity_opt"], crop["humidity_tol"],
        [max(10, crop["humidity_tol"][0] - 15), min(99, crop["humidity_tol"][1] + 5)], floor=0.45,
    )

    # Soil pH & texture
    f_ph = trap_response(soil_ph, crop["ph_opt"], crop["ph_tol"], crop["ph_crit"], floor=0.18)
    f_tex = 1.0 if soil_type in crop["soil_textures_opt"] else (0.91 if soil_type in crop["soil_textures_tol"] else 0.76)
    f_soil = clamp(f_ph * f_tex, 0.15, 1.0)

    # Nutrients (Mitscherlich response blended with Liebig minimum)
    n_req, p_req, k_req = crop["npk_req"]
    fn_c, fp_c, fk_c = FERTILIZER_CONTENT.get(fert_type, (0.0, 0.0, 0.0))
    legume_n = 0.42 * n_req if crop.get("is_legume") else 0.0
    rot_n = 16.0 if prev_crop in LEGUME_CROPS and not crop.get("is_legume") else 0.0
    ph_avail = 0.62 + 0.38 * f_ph

    def mits(sup: float, req: float) -> float:
        return 1.0 if req <= 0 else clamp(1.0 - math.exp(-2.3 * max(0.0, sup) / req), 0.22, 1.0)

    f_n = mits((n_kg * 0.42 + fert_qty * fn_c + manure_qty * 0.005 + legume_n + rot_n) * ph_avail, n_req)
    f_p = mits((p_kg * 1.45 + fert_qty * fp_c + manure_qty * 0.0025) * ph_avail, p_req)
    f_k = mits((k_kg * 0.50 + fert_qty * fk_c + manure_qty * 0.005) * (0.78 + 0.22 * f_ph), k_req)
    f_oc = clamp(oc_pct / max(0.25, crop["oc_opt"]), 0.35, 1.0)
    f_nutr = clamp((0.50 * min(f_n, f_p, f_k) + 0.50 * ((f_n * f_p * f_k) ** (1 / 3))) * (0.88 + 0.12 * f_oc), 0.18, 1.0)

    # Management (sowing delay & farming method)
    f_delay = clamp(1.0 - max(0.0, sowing_delay_days) * 0.008, 0.78, 1.0)
    method_mod = {"conventional": 1.00, "mixed": 1.01, "organic": 0.94, "natural": 0.89}.get(farming_method, 0.97)
    f_mgmt = f_delay * method_mod

    # Non-linear combination + critical limit check + realistic unobserved variability
    limiting = min(f_temp, f_water, f_soil, f_nutr)
    core_prod = f_temp * f_water * f_soil * f_nutr
    stress_index = (0.55 * limiting + 0.45 * (core_prod ** 0.50)) * (0.86 + 0.14 * f_hum) * f_mgmt
    if min(f_temp, f_water, f_ph) < 0.24:
        stress_index = min(stress_index, min(f_temp, f_water, f_ph) * 0.95)

    # Unobserved stochastic factors: cultivar/seed quality, pest/disease, local soil depth, harvest losses
    unobserved_factor = clamp(rng.lognormvariate(0.0, 0.13), 0.65, 1.32)
    # Occasional unobserved pest/weather-event shock (~7% of scenarios)
    if rng.random() < 0.07:
        unobserved_factor *= rng.uniform(0.55, 0.82)

    # Regional climate modifier
    clim_fit = trap_response(region["seasons"][season]["temp_mean"], crop["temp_opt"], crop["temp_tol"], crop["temp_crit"])
    attainable = crop["attainable_yield_t_ha"] * clamp(0.88 + 0.16 * clim_fit, 0.85, 1.06)

    min_plausible = round(0.04 * crop["attainable_yield_t_ha"], 4)
    max_plausible = round(1.12 * crop["attainable_yield_t_ha"], 4)
    raw_yield = clamp(attainable * stress_index * unobserved_factor, min_plausible, max_plausible)

    # Generate positive area and derive production -> yield = production / area
    area_ha = round(math.exp(rng.uniform(math.log(0.25), math.log(10.0))), 3)
    production_t = round(raw_yield * area_ha, 4)
    yield_t_ha = round(production_t / area_ha, 4)
    return yield_t_ha, area_ha, production_t


def assign_soil_with_sources(
    rng: random.Random,
    true_soil: dict[str, Any],
    region: dict[str, Any],
    crop: dict[str, Any],
) -> dict[str, Any]:
    """Simulate value-source priority: farmer_provided -> external_location_data -> missing."""
    out: dict[str, Any] = {}
    # Decide soil profile mode
    mode = rng.choices(
        ["farmer_full", "farmer_partial_ext", "external_only", "mixed_missing", "all_missing"],
        weights=[0.24, 0.28, 0.22, 0.18, 0.08],
        k=1,
    )[0]

    def emit(key: str, true_val: Any, ext_val: Any, source_key: str, p_farmer: float, p_ext: float) -> None:
        if mode == "all_missing":
            out[key] = ""
            out[source_key] = "missing"
            return
        if mode == "farmer_full":
            out[key] = true_val
            out[source_key] = "farmer_provided"
            return
        if mode == "external_only":
            if rng.random() < 0.85:
                out[key] = ext_val
                out[source_key] = "external_location_data"
            else:
                out[key] = ""
                out[source_key] = "missing"
            return
        r = rng.random()
        if r < p_farmer:
            out[key] = true_val
            out[source_key] = "farmer_provided"
        elif r < p_farmer + p_ext:
            out[key] = ext_val
            out[source_key] = "external_location_data"
        else:
            out[key] = ""
            out[source_key] = "missing"

    # External location-level soil estimates carry realistic coarseness/noise relative to plot truth
    ext_texture = rng.choice(region["textures"]) if rng.random() < 0.45 else true_soil["soil_type"]
    ext_ph = round(clamp(true_soil["soil_ph"] + rng.gauss(0.0, 0.35), 4.0, 9.4), 2)
    ext_n = round(clamp(true_soil["nitrogen_kg_ha"] + rng.gauss(0.0, 48.0), 40.0, 620.0), 1)
    ext_p = round(clamp(true_soil["phosphorus_kg_ha"] + rng.gauss(0.0, 4.5), 2.0, 50.0), 1)
    ext_k = round(clamp(true_soil["potassium_kg_ha"] + rng.gauss(0.0, 38.0), 30.0, 450.0), 1)
    ext_oc = round(clamp(true_soil["organic_carbon"] + rng.gauss(0.0, 0.14), 0.12, 1.65), 2)

    if mode == "farmer_partial_ext":
        emit("soil_type", true_soil["soil_type"], ext_texture, "soil_type_source", 0.72, 0.22)
        emit("soil_ph", true_soil["soil_ph"], ext_ph, "soil_ph_source", 0.45, 0.40)
        emit("nitrogen_kg_ha", true_soil["nitrogen_kg_ha"], ext_n, "nitrogen_source", 0.30, 0.48)
        emit("phosphorus_kg_ha", true_soil["phosphorus_kg_ha"], ext_p, "phosphorus_source", 0.30, 0.48)
        emit("potassium_kg_ha", true_soil["potassium_kg_ha"], ext_k, "potassium_source", 0.30, 0.48)
        emit("organic_carbon", true_soil["organic_carbon"], ext_oc, "organic_carbon_source", 0.25, 0.45)
    else:  # mixed_missing
        emit("soil_type", true_soil["soil_type"], ext_texture, "soil_type_source", 0.45, 0.25)
        emit("soil_ph", true_soil["soil_ph"], ext_ph, "soil_ph_source", 0.25, 0.30)
        emit("nitrogen_kg_ha", true_soil["nitrogen_kg_ha"], ext_n, "nitrogen_source", 0.15, 0.25)
        emit("phosphorus_kg_ha", true_soil["phosphorus_kg_ha"], ext_p, "phosphorus_source", 0.15, 0.25)
        emit("potassium_kg_ha", true_soil["potassium_kg_ha"], ext_k, "potassium_source", 0.15, 0.25)
        emit("organic_carbon", true_soil["organic_carbon"], ext_oc, "organic_carbon_source", 0.15, 0.25)
    return out


def make_weather_view(
    rng: random.Random,
    stage: str,
    clim: dict[str, Any],
    realized: dict[str, float],
    duration_days: int,
    progress_frac: float,
) -> dict[str, Any]:
    """Build strictly timing-safe weather features for a stage.

    NEVER exposes complete realized growing-season weather for either stage.
    """
    blank_w = {
        "rainfall_mm": "", "temp_min_c": "", "temp_max_c": "", "temp_avg_c": "", "humidity_pct": "",
    }
    # Historical climatology (available both stages unless simulated missing)
    hist_available = rng.random() < 0.90
    if hist_available:
        hist_t_avg = round(clim["temp_mean"] + rng.gauss(0.0, 0.45), 2)
        h_range = clamp(clim["temp_range"] + rng.gauss(0.0, 0.8), 4.0, 17.0)
        hist = {
            "rainfall_mm": round(max(10.0, clim["rain_mm"] * rng.uniform(0.92, 1.08)), 1),
            "temp_avg_c": hist_t_avg,
            "temp_min_c": round(hist_t_avg - h_range / 2.0, 2),
            "temp_max_c": round(hist_t_avg + h_range / 2.0, 2),
            "humidity_pct": round(clamp(clim["humidity"] + rng.gauss(0.0, 2.5), 15.0, 96.0), 1),
        }
        hist_src = "historical"
    else:
        hist = dict(blank_w)
        hist_src = "missing"

    if stage == "before_sowing":
        # Observed weather is ALWAYS missing before sowing
        obs = dict(blank_w)
        obs_src = "missing"

        # Seasonal forecast available ~55% of scenarios (noisy skill, NOT exact realized weather)
        fc_available = rng.random() < 0.55
        if fc_available:
            # Skillful blend of historical mean + realized anomaly + substantial forecast error
            rain_fc = max(10.0, (0.55 * clim["rain_mm"] + 0.45 * realized["rain_mm"]) * rng.uniform(0.80, 1.22))
            t_avg_fc = (0.55 * clim["temp_mean"] + 0.45 * realized["temp_avg_c"]) + rng.gauss(0.0, 1.35)
            fc_range = clamp((realized["temp_max_c"] - realized["temp_min_c"]) + rng.gauss(0.0, 1.1), 4.0, 17.5)
            fc = {
                "rainfall_mm": round(rain_fc, 1),
                "temp_avg_c": round(t_avg_fc, 2),
                "temp_min_c": round(t_avg_fc - fc_range / 2.0, 2),
                "temp_max_c": round(t_avg_fc + fc_range / 2.0, 2),
                "humidity_pct": round(clamp((0.55 * clim["humidity"] + 0.45 * realized["humidity_pct"]) + rng.gauss(0.0, 5.5), 15.0, 97.0), 1),
            }
            fc_src = "forecast"
        else:
            fc = dict(blank_w)
            fc_src = "missing"

        # Combined summary uses forecast when available, else historical, else missing
        if fc_available:
            summary = dict(fc)
            overall_src = "historical_plus_forecast" if hist_available else "forecast"
        elif hist_available:
            summary = dict(hist)
            overall_src = "historical"
        else:
            summary = dict(blank_w)
            overall_src = "missing"
    else:
        # during_growth: observed weather accumulated ONLY up to prediction date (progress_frac in 0.30..0.75)
        obs_available = rng.random() < 0.88
        if obs_available:
            # Accumulated rainfall is strictly partial season (< full season realized rainfall)
            obs_rain = round(max(2.0, realized["rain_mm"] * progress_frac * rng.uniform(0.85, 1.15)), 1)
            obs_rain = min(obs_rain, round(realized["rain_mm"] * 0.92, 1))
            obs_t_avg = round(realized["temp_avg_c"] + rng.gauss(0.0, 0.85), 2)
            o_range = clamp((realized["temp_max_c"] - realized["temp_min_c"]) + rng.gauss(0.0, 0.9), 4.0, 17.5)
            obs = {
                "rainfall_mm": obs_rain,
                "temp_avg_c": obs_t_avg,
                "temp_min_c": round(obs_t_avg - o_range / 2.0, 2),
                "temp_max_c": round(obs_t_avg + o_range / 2.0, 2),
                "humidity_pct": round(clamp(realized["humidity_pct"] + rng.gauss(0.0, 3.8), 15.0, 97.0), 1),
            }
            obs_src = "observed"
        else:
            obs = dict(blank_w)
            obs_src = "missing"

        # Remaining-period forecast (available ~65% of scenarios; noisy, never exact full realized season)
        rem_frac = 1.0 - progress_frac
        fc_available = rng.random() < 0.65
        if fc_available:
            rem_rain = max(4.0, (0.35 * clim["rain_mm"] + 0.65 * realized["rain_mm"]) * rem_frac * rng.uniform(0.82, 1.20))
            fc_t_avg = (0.35 * clim["temp_mean"] + 0.65 * realized["temp_avg_c"]) + rng.gauss(0.0, 1.05)
            fc_range = clamp((realized["temp_max_c"] - realized["temp_min_c"]) + rng.gauss(0.0, 1.0), 4.0, 17.5)
            fc = {
                "rainfall_mm": round(rem_rain, 1),
                "temp_avg_c": round(fc_t_avg, 2),
                "temp_min_c": round(fc_t_avg - fc_range / 2.0, 2),
                "temp_max_c": round(fc_t_avg + fc_range / 2.0, 2),
                "humidity_pct": round(clamp((0.35 * clim["humidity"] + 0.65 * realized["humidity_pct"]) + rng.gauss(0.0, 4.8), 15.0, 97.0), 1),
            }
            fc_src = "forecast"
        else:
            fc = dict(blank_w)
            fc_src = "missing"

        # Combined available seasonal estimate (strictly assembled from obs + remaining fc/hist)
        if obs_available and fc_available:
            summary = {
                "rainfall_mm": round(obs["rainfall_mm"] + fc["rainfall_mm"], 1),
                "temp_avg_c": round(progress_frac * obs["temp_avg_c"] + rem_frac * fc["temp_avg_c"], 2),
                "temp_min_c": round(progress_frac * obs["temp_min_c"] + rem_frac * fc["temp_min_c"], 2),
                "temp_max_c": round(progress_frac * obs["temp_max_c"] + rem_frac * fc["temp_max_c"], 2),
                "humidity_pct": round(progress_frac * obs["humidity_pct"] + rem_frac * fc["humidity_pct"], 1),
            }
            overall_src = "observed_plus_forecast"
        elif obs_available and hist_available:
            summary = {
                "rainfall_mm": round(obs["rainfall_mm"] + hist["rainfall_mm"] * rem_frac, 1),
                "temp_avg_c": round(progress_frac * obs["temp_avg_c"] + rem_frac * hist["temp_avg_c"], 2),
                "temp_min_c": round(progress_frac * obs["temp_min_c"] + rem_frac * hist["temp_min_c"], 2),
                "temp_max_c": round(progress_frac * obs["temp_max_c"] + rem_frac * hist["temp_max_c"], 2),
                "humidity_pct": round(progress_frac * obs["humidity_pct"] + rem_frac * hist["humidity_pct"], 1),
            }
            overall_src = "observed_plus_historical"
        elif obs_available:
            summary = dict(obs)
            overall_src = "observed"
        elif fc_available:
            summary = dict(fc)
            overall_src = "forecast"
        elif hist_available:
            summary = dict(hist)
            overall_src = "historical"
        else:
            summary = dict(blank_w)
            overall_src = "missing"

    return {
        "weather_rainfall_mm": summary["rainfall_mm"],
        "weather_temp_min_c": summary["temp_min_c"],
        "weather_temp_max_c": summary["temp_max_c"],
        "weather_temp_avg_c": summary["temp_avg_c"],
        "weather_humidity_pct": summary["humidity_pct"],
        "weather_hist_rainfall_mm": hist["rainfall_mm"],
        "weather_hist_temp_min_c": hist["temp_min_c"],
        "weather_hist_temp_max_c": hist["temp_max_c"],
        "weather_hist_temp_avg_c": hist["temp_avg_c"],
        "weather_hist_humidity_pct": hist["humidity_pct"],
        "weather_obs_rainfall_mm": obs["rainfall_mm"],
        "weather_obs_temp_min_c": obs["temp_min_c"],
        "weather_obs_temp_max_c": obs["temp_max_c"],
        "weather_obs_temp_avg_c": obs["temp_avg_c"],
        "weather_obs_humidity_pct": obs["humidity_pct"],
        "weather_forecast_rainfall_mm": fc["rainfall_mm"],
        "weather_forecast_temp_min_c": fc["temp_min_c"],
        "weather_forecast_temp_max_c": fc["temp_max_c"],
        "weather_forecast_temp_avg_c": fc["temp_avg_c"],
        "weather_forecast_humidity_pct": fc["humidity_pct"],
        "weather_hist_source": hist_src,
        "weather_obs_source": obs_src,
        "weather_forecast_source": fc_src,
        "weather_data_source": overall_src,
    }


def generate() -> dict[str, Any]:
    crops, regions, combos = load_catalogue()
    rng = random.Random(RANDOM_SEED)
    DATA_DIR.mkdir(parents=True, exist_ok=True)

    # Guarantee every one of the 746 valid crop-state-season combos is covered evenly across 5,000 scenarios
    combo_pool = combos * (EXPECTED_SCENARIOS // len(combos))
    remainder = EXPECTED_SCENARIOS - len(combo_pool)
    extra_combos = list(combos)
    rng.shuffle(extra_combos)
    combo_pool.extend(extra_combos[:remainder])
    rng.shuffle(combo_pool)

    seen_scenario_keys: set[tuple[str, str, str, int]] = set()
    rows: list[dict[str, Any]] = []
    rec_idx = 1

    prev_crop_options = ["wheat", "rice", "maize", "chickpea", "mungbean", "mustard", "soybean", "groundnut", "pearl_millet", "none"]

    for s_idx, (crop, state, season) in enumerate(combo_pool, start=1):
        region = regions[state]
        clim = region["seasons"][season]

        # Pick unique (crop_id, district, season, year)
        district = ""
        year = 2020
        for _ in range(100):
            cand_dist = rng.choice(region["districts"])[0]
            cand_year = rng.choice(YEARS)
            key = (crop["crop_id"], cand_dist, season, cand_year)
            if key not in seen_scenario_keys:
                seen_scenario_keys.add(key)
                district, year = cand_dist, cand_year
                break
        if not district:
            # Deterministic fallback scan over all valid (district, year) pairs
            for d_entry in region["districts"]:
                for y_cand in YEARS:
                    key = (crop["crop_id"], d_entry[0], season, y_cand)
                    if key not in seen_scenario_keys:
                        seen_scenario_keys.add(key)
                        district, year = d_entry[0], y_cand
                        break
                if district:
                    break
        if not district:
            raise RuntimeError(f"Could not allocate unique (crop, district, season, year) for {crop['crop_id']} in {state}/{season}")

        scenario_id = f"SCN-{s_idx:05d}"
        duration_days = rng.randint(crop["duration_days"][0], crop["duration_days"][1])
        sowing_dt = sample_sowing_date(rng, season, year)
        sm, sd, em, ed = SEASON_SOWING_WINDOWS[season]
        win_end = date(year, em, ed)
        if win_end < date(year, sm, sd):
            win_end = date(year + 1, em, ed)
        sowing_delay_days = max(0, (sowing_dt - win_end).days)

        # True latent soil
        soil_type = rng.choice(region["textures"] + crop["soil_textures_opt"])
        ph_lo, ph_hi = region["ph_range"]
        true_ph = round(clamp(rng.uniform(ph_lo - 0.5, ph_hi + 0.5), 3.9, 9.4), 2)
        true_n = round(clamp(rng.gauss(275, 110), 50.0, 620.0), 1)
        true_p = round(clamp(rng.gauss(17, 8.5), 2.0, 48.0), 1)
        true_k = round(clamp(rng.gauss(185, 85), 35.0, 450.0), 1)
        true_oc = round(clamp(rng.gauss(0.58, 0.24), 0.14, 1.55), 2)
        true_soil = {
            "soil_type": soil_type, "soil_ph": true_ph,
            "nitrogen_kg_ha": true_n, "phosphorus_kg_ha": true_p,
            "potassium_kg_ha": true_k, "organic_carbon": true_oc,
        }

        # True latent realized weather (NEVER exposed directly as a feature!)
        rain_anom = clamp(rng.lognormvariate(0.0, 0.28), 0.35, 1.95)
        realized_rain = round(max(12.0, clim["rain_mm"] * rain_anom), 1)
        realized_t_avg = round(clim["temp_mean"] + rng.gauss(0.0, 2.3), 2)
        t_range = clamp(clim["temp_range"] + rng.gauss(0.0, 1.5), 4.0, 17.5)
        realized_t_max = round(realized_t_avg + t_range / 2.0, 2)
        realized_t_min = round(realized_t_avg - t_range / 2.0, 2)
        realized_hum = round(clamp(clim["humidity"] + rng.gauss(0.0, 8.0), 16.0, 97.0), 1)
        realized_weather = {
            "rain_mm": realized_rain, "temp_avg_c": realized_t_avg,
            "temp_max_c": realized_t_max, "temp_min_c": realized_t_min,
            "humidity_pct": realized_hum,
        }

        # Water / irrigation
        prefs = crop["irr_pref"]
        if "rainfed" in prefs and realized_rain >= crop["water_req_mm"] * 0.72:
            irr_avail = rng.choices(["none", "limited", "adequate"], weights=[0.42, 0.33, 0.25], k=1)[0]
        else:
            irr_avail = rng.choices(["none", "limited", "adequate"], weights=[0.20, 0.40, 0.40], k=1)[0]
        if irr_avail == "none":
            irr_type = "rainfed"
        else:
            non_rain = [p for p in prefs if p != "rainfed"] or ["well", "canal"]
            irr_type = rng.choice(non_rain)

        # Farming practices
        n_req = crop["npk_req"][0]
        fert_type = rng.choice(["urea", "dap", "mop", "npk_complex", "organic", "none"])
        fert_qty = 0.0 if fert_type == "none" else round(clamp(rng.uniform(0.25, 1.45) * max(n_req, 50) * 1.1, 15.0, 420.0), 1)
        manure_usage = rng.choices(["yes", "no"], weights=[0.45, 0.55], k=1)[0]
        manure_qty = round(rng.uniform(1000.0, 9000.0), 1) if manure_usage == "yes" else 0.0
        farming_method = rng.choices(["conventional", "mixed", "organic", "natural"], weights=[0.56, 0.20, 0.16, 0.08], k=1)[0]
        prev_crop = rng.choice([p for p in prev_crop_options if p != crop["crop_id"]])

        # Target yield (shared by BOTH paired records)
        yield_t_ha, area_ha, production_t = compute_latent_yield(
            rng, crop, region, season, soil_type, true_ph, true_n, true_p, true_k, true_oc,
            irr_avail, fert_type, fert_qty, manure_qty, farming_method, prev_crop,
            realized_rain, realized_t_avg, realized_t_max, realized_t_min, realized_hum, sowing_delay_days,
        )

        # Soil values with explicit source priority (shared for the farm scenario)
        soil_obs = assign_soil_with_sources(rng, true_soil, region, crop)

        # Realistic optional-input missingness for water & farming practices
        irr_missing = rng.random() < 0.12
        fert_missing = rng.random() < 0.20
        manure_missing = rng.random() < 0.25
        method_missing = rng.random() < 0.18
        prev_missing = rng.random() < 0.28
        sowing_missing = rng.random() < 0.10

        # Emit PAIRED records: (1) before_sowing, (2) during_growth
        progress_during = round(rng.uniform(0.30, 0.75), 3)
        for stage in ("before_sowing", "during_growth"):
            prog = 0.0 if stage == "before_sowing" else progress_during
            pred_date = (sowing_dt - timedelta(days=rng.randint(5, 25))) if stage == "before_sowing" else (sowing_dt + timedelta(days=max(10, round(duration_days * prog))))
            w_view = make_weather_view(rng, stage, clim, realized_weather, duration_days, prog)

            # Before sowing, exact sowing_date/month may still be planned or missing more often
            hide_sowing = sowing_missing or (stage == "before_sowing" and rng.random() < 0.08)

            row: dict[str, Any] = {
                "record_id": f"P3-{rec_idx:05d}",
                "scenario_id": scenario_id,
                "record_status": "SYNTHETIC_PAIRED_SIMULATION",
                "is_synthetic": True,
                "simulation_version": SIMULATION_VERSION,
                "random_seed": RANDOM_SEED,
                "prediction_stage": stage,
                "prediction_date": pred_date.isoformat(),
                "observation_progress_frac": prog,
                "crop_id": crop["crop_id"],
                "crop_name": crop["crop_name"],
                "crop_category": crop["category"],
                "crop_duration_days": duration_days,
                "state": state,
                "district": district,
                "agro_climatic_zone": region.get("agro_zone", ""),
                "season": season,
                "year": year,
                **soil_obs,
                **w_view,
                "irrigation_availability": "" if irr_missing else irr_avail,
                "irrigation_type": "" if irr_missing else irr_type,
                "fertilizer_type": "" if fert_missing else fert_type,
                "fertilizer_quantity_kg_ha": "" if fert_missing else fert_qty,
                "organic_manure_usage": "" if manure_missing else manure_usage,
                "organic_manure_quantity_kg_ha": "" if manure_missing else manure_qty,
                "farming_method": "" if method_missing else farming_method,
                "sowing_date": "" if hide_sowing else sowing_dt.isoformat(),
                "sowing_month": "" if hide_sowing else sowing_dt.month,
                "previous_crop": "" if prev_missing else prev_crop,
                "harvested_area_hectares": area_ha,
                "production_tonnes": production_t,
                "yield_tonnes_per_hectare": yield_t_ha,
            }
            rows.append(row)
            rec_idx += 1

    with DATASET_PATH.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=DATASET_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    summary = {
        "scenarios": len(seen_scenario_keys),
        "records": len(rows),
        "crops": len({r["crop_id"] for r in rows}),
        "states_uts": len({r["state"] for r in rows}),
        "combos": len({(r["crop_id"], r["state"], r["season"]) for r in rows}),
        "districts": len({(r["state"], r["district"]) for r in rows}),
        "stage_counts": dict(Counter(r["prediction_stage"] for r in rows)),
        "dataset_path": str(DATASET_PATH),
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    generate()
