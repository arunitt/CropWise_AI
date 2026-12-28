"""Load the saved Yield Prediction combined yield model and run sample predictions for both stages."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import joblib
import numpy as np

PHASE3_ROOT = Path(__file__).resolve().parents[1]
if str(PHASE3_ROOT) not in sys.path:
    sys.path.insert(0, str(PHASE3_ROOT))

from config.feature_config import MODELS_DIR, REPORTS_DIR, rows_to_feature_matrix


def predict_yield(sample_rows: list[dict[str, Any]]) -> list[float]:
    model = joblib.load(MODELS_DIR / "best_yield_model.joblib")
    X = np.array(rows_to_feature_matrix(sample_rows), dtype=object)
    preds = np.maximum(0.0, model.predict(X))
    return [round(float(p), 3) for p in preds]


def main() -> int:
    metadata = json.loads((MODELS_DIR / "model_metadata.json").read_text(encoding="utf-8"))

    samples: list[dict[str, Any]] = [
        {
            "label": "Wheat / Rajasthan / Rabi — before_sowing (partial missing soil lab)",
            "prediction_stage": "before_sowing",
            "observation_progress_frac": 0.0,
            "crop_id": "wheat", "crop_name": "Wheat", "crop_category": "cereals_millets", "crop_duration_days": 130,
            "state": "Rajasthan", "district": "Jaipur", "agro_climatic_zone": "Western Dry & Semi-Arid Plains",
            "season": "Rabi", "year": 2025,
            "soil_type": "Loam", "soil_type_source": "farmer_provided",
            "soil_ph": 7.4, "soil_ph_source": "farmer_provided",
            "nitrogen_kg_ha": "", "nitrogen_source": "missing",
            "phosphorus_kg_ha": "", "phosphorus_source": "missing",
            "potassium_kg_ha": "", "potassium_source": "missing",
            "organic_carbon": "", "organic_carbon_source": "missing",
            "weather_rainfall_mm": 38.0, "weather_temp_min_c": 11.0, "weather_temp_max_c": 24.5,
            "weather_temp_avg_c": 17.8, "weather_humidity_pct": 48.0,
            "weather_hist_rainfall_mm": 32.0, "weather_hist_temp_min_c": 11.1, "weather_hist_temp_max_c": 24.6,
            "weather_hist_temp_avg_c": 17.8, "weather_hist_humidity_pct": 48.0,
            "weather_obs_rainfall_mm": "", "weather_obs_temp_min_c": "", "weather_obs_temp_max_c": "",
            "weather_obs_temp_avg_c": "", "weather_obs_humidity_pct": "",
            "weather_forecast_rainfall_mm": 38.0, "weather_forecast_temp_min_c": 11.0, "weather_forecast_temp_max_c": 24.5,
            "weather_forecast_temp_avg_c": 17.8, "weather_forecast_humidity_pct": 48.0,
            "weather_hist_source": "historical", "weather_obs_source": "missing",
            "weather_forecast_source": "forecast", "weather_data_source": "historical_plus_forecast",
            "irrigation_availability": "adequate", "irrigation_type": "well",
            "fertilizer_type": "dap", "fertilizer_quantity_kg_ha": 120.0,
            "organic_manure_usage": "yes", "organic_manure_quantity_kg_ha": 4000.0,
            "farming_method": "conventional", "sowing_month": 11, "previous_crop": "pearl_millet",
        },
        {
            "label": "Wheat / Rajasthan / Rabi — during_growth (observed + forecast, same farm)",
            "prediction_stage": "during_growth",
            "observation_progress_frac": 0.55,
            "crop_id": "wheat", "crop_name": "Wheat", "crop_category": "cereals_millets", "crop_duration_days": 130,
            "state": "Rajasthan", "district": "Jaipur", "agro_climatic_zone": "Western Dry & Semi-Arid Plains",
            "season": "Rabi", "year": 2025,
            "soil_type": "Loam", "soil_type_source": "farmer_provided",
            "soil_ph": 7.4, "soil_ph_source": "farmer_provided",
            "nitrogen_kg_ha": "", "nitrogen_source": "missing",
            "phosphorus_kg_ha": "", "phosphorus_source": "missing",
            "potassium_kg_ha": "", "potassium_source": "missing",
            "organic_carbon": "", "organic_carbon_source": "missing",
            "weather_rainfall_mm": 44.0, "weather_temp_min_c": 10.6, "weather_temp_max_c": 24.0,
            "weather_temp_avg_c": 17.3, "weather_humidity_pct": 50.0,
            "weather_hist_rainfall_mm": 32.0, "weather_hist_temp_min_c": 11.1, "weather_hist_temp_max_c": 24.6,
            "weather_hist_temp_avg_c": 17.8, "weather_hist_humidity_pct": 48.0,
            "weather_obs_rainfall_mm": 24.0, "weather_obs_temp_min_c": 10.5, "weather_obs_temp_max_c": 23.8,
            "weather_obs_temp_avg_c": 17.1, "weather_obs_humidity_pct": 51.0,
            "weather_forecast_rainfall_mm": 20.0, "weather_forecast_temp_min_c": 10.8, "weather_forecast_temp_max_c": 24.3,
            "weather_forecast_temp_avg_c": 17.6, "weather_forecast_humidity_pct": 49.0,
            "weather_hist_source": "historical", "weather_obs_source": "observed",
            "weather_forecast_source": "forecast", "weather_data_source": "observed_plus_forecast",
            "irrigation_availability": "adequate", "irrigation_type": "well",
            "fertilizer_type": "dap", "fertilizer_quantity_kg_ha": 120.0,
            "organic_manure_usage": "yes", "organic_manure_quantity_kg_ha": 4000.0,
            "farming_method": "conventional", "sowing_month": 11, "previous_crop": "pearl_millet",
        },
        {
            "label": "Rice / Punjab / Kharif — during_growth (external soil, missing farming practices)",
            "prediction_stage": "during_growth",
            "observation_progress_frac": 0.50,
            "crop_id": "rice", "crop_name": "Rice", "crop_category": "cereals_millets", "crop_duration_days": 130,
            "state": "Punjab", "district": "Ludhiana", "agro_climatic_zone": "Trans-Gangetic Plains",
            "season": "Kharif", "year": 2025,
            "soil_type": "Clay Loam", "soil_type_source": "external_location_data",
            "soil_ph": 7.6, "soil_ph_source": "external_location_data",
            "nitrogen_kg_ha": 260.0, "nitrogen_source": "external_location_data",
            "phosphorus_kg_ha": 16.0, "phosphorus_source": "external_location_data",
            "potassium_kg_ha": 180.0, "potassium_source": "external_location_data",
            "organic_carbon": 0.52, "organic_carbon_source": "external_location_data",
            "weather_rainfall_mm": 610.0, "weather_temp_min_c": 25.4, "weather_temp_max_c": 34.0,
            "weather_temp_avg_c": 29.7, "weather_humidity_pct": 71.0,
            "weather_hist_rainfall_mm": 540.0, "weather_hist_temp_min_c": 25.9, "weather_hist_temp_max_c": 34.5,
            "weather_hist_temp_avg_c": 30.2, "weather_hist_humidity_pct": 69.0,
            "weather_obs_rainfall_mm": 320.0, "weather_obs_temp_min_c": 25.2, "weather_obs_temp_max_c": 33.8,
            "weather_obs_temp_avg_c": 29.5, "weather_obs_humidity_pct": 72.0,
            "weather_forecast_rainfall_mm": 290.0, "weather_forecast_temp_min_c": 25.6, "weather_forecast_temp_max_c": 34.2,
            "weather_forecast_temp_avg_c": 29.9, "weather_forecast_humidity_pct": 70.0,
            "weather_hist_source": "historical", "weather_obs_source": "observed",
            "weather_forecast_source": "forecast", "weather_data_source": "observed_plus_forecast",
            "irrigation_availability": "adequate", "irrigation_type": "canal",
            "fertilizer_type": "", "fertilizer_quantity_kg_ha": "",
            "organic_manure_usage": "", "organic_manure_quantity_kg_ha": "",
            "farming_method": "", "sowing_month": 6, "previous_crop": "",
        },
        {
            "label": "Sugarcane / Maharashtra / Perennial — before_sowing (all soil & weather missing)",
            "prediction_stage": "before_sowing",
            "observation_progress_frac": 0.0,
            "crop_id": "sugarcane", "crop_name": "Sugarcane", "crop_category": "fibre_commercial", "crop_duration_days": 330,
            "state": "Maharashtra", "district": "Kolhapur", "agro_climatic_zone": "Western Plateau & Konkan",
            "season": "Perennial", "year": 2025,
            "soil_type": "", "soil_type_source": "missing",
            "soil_ph": "", "soil_ph_source": "missing",
            "nitrogen_kg_ha": "", "nitrogen_source": "missing",
            "phosphorus_kg_ha": "", "phosphorus_source": "missing",
            "potassium_kg_ha": "", "potassium_source": "missing",
            "organic_carbon": "", "organic_carbon_source": "missing",
            "weather_rainfall_mm": "", "weather_temp_min_c": "", "weather_temp_max_c": "",
            "weather_temp_avg_c": "", "weather_humidity_pct": "",
            "weather_hist_rainfall_mm": "", "weather_hist_temp_min_c": "", "weather_hist_temp_max_c": "",
            "weather_hist_temp_avg_c": "", "weather_hist_humidity_pct": "",
            "weather_obs_rainfall_mm": "", "weather_obs_temp_min_c": "", "weather_obs_temp_max_c": "",
            "weather_obs_temp_avg_c": "", "weather_obs_humidity_pct": "",
            "weather_forecast_rainfall_mm": "", "weather_forecast_temp_min_c": "", "weather_forecast_temp_max_c": "",
            "weather_forecast_temp_avg_c": "", "weather_forecast_humidity_pct": "",
            "weather_hist_source": "missing", "weather_obs_source": "missing",
            "weather_forecast_source": "missing", "weather_data_source": "missing",
            "irrigation_availability": "adequate", "irrigation_type": "drip",
            "fertilizer_type": "npk_complex", "fertilizer_quantity_kg_ha": 240.0,
            "organic_manure_usage": "yes", "organic_manure_quantity_kg_ha": 6000.0,
            "farming_method": "conventional", "sowing_month": 2, "previous_crop": "soybean",
        },
    ]

    preds = predict_yield(samples)
    output = {
        "disclaimer": "SYNTHETIC EXPERIMENTAL PREDICTIONS — NOT validated real-world agricultural yields.",
        "model": metadata["best_model_name"],
        "predictions": [
            {
                "case": s["label"],
                "prediction_stage": s["prediction_stage"],
                "crop_id": s["crop_id"],
                "state": s["state"],
                "district": s["district"],
                "predicted_yield_tonnes_per_hectare": p,
            }
            for s, p in zip(samples, preds)
        ],
    }
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)
    (REPORTS_DIR / "sample_predictions.json").write_text(json.dumps(output, indent=2), encoding="utf-8")
    print(json.dumps(output, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
