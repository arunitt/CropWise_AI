"""Tests for Crop Success and Yield Prediction model integration, mappings, and routes."""

from __future__ import annotations

import json
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException

from app import ml_routes, ml_service


class MLIntegrationTests(unittest.TestCase):
    def setUp(self):
        ml_service.clear_caches()

    def test_01_model_loading_and_feature_list_alignment(self):
        p2_model, p2_meta = ml_service.load_phase2_bundle()
        p3_model, p3_meta = ml_service.load_phase3_bundle()
        self.assertIsNotNone(p2_model)
        self.assertIsNotNone(p3_model)

        self.assertEqual(list(ml_service.PHASE2_CAT_FEATURES), p2_meta["features"]["categorical"])
        self.assertEqual(list(ml_service.PHASE2_NUM_FEATURES), p2_meta["features"]["numeric"])
        self.assertEqual(list(ml_service.PHASE2_MISS_FEATURES), p2_meta["features"]["missing_indicators"])

        self.assertEqual(list(ml_service.PHASE3_CAT_FEATURES), p3_meta["features"]["categorical"])
        self.assertEqual(list(ml_service.PHASE3_NUM_FEATURES), p3_meta["features"]["numeric"])

    def test_02_phase2_feature_mapping_and_unit_conversion(self):
        cat = ml_service.load_catalogue()
        crop = cat["crops_by_id"]["wheat"]
        region = cat["regions_by_state"]["Rajasthan"]
        district = {"name": "Jaipur", "latitude": 26.9124, "longitude": 75.7873}

        row, prov = ml_service.map_phase2_features(
            {
                "state": "Rajasthan", "district": "Jaipur", "season": "Rabi",
                "fertilizer_type": "npk_complex", "fertilizer_quantity": 100, "fertilizer_unit": "kg/ha",
                "organic_manure_usage": "yes", "manure_quantity": 2500, "manure_unit": "kg/ha",
                "soil_ph": 7.2,
            },
            crop, region, district,
        )
        self.assertEqual(row["fertilizer_type"], "other")
        self.assertAlmostEqual(row["manure_quantity_t_ha"], 2.5)
        self.assertEqual(row["missing_npk"], 1.0)
        self.assertEqual(row["missing_soil_ph"], 0.0)
        self.assertEqual(row["missing_weather"], 1.0)
        self.assertIn("soil_ph", prov["farmer_provided"])
        self.assertIn("seasonal_weather", prov["missing"])

    def test_03_phase3_feature_mapping_timing_safe_and_no_leakage(self):
        cat = ml_service.load_catalogue()
        crop = cat["crops_by_id"]["wheat"]
        region = cat["regions_by_state"]["Rajasthan"]
        district = {"name": "Jaipur", "latitude": 26.9124, "longitude": 75.7873}

        row_bs, _ = ml_service.map_phase3_features(
            {
                "state": "Rajasthan", "district": "Jaipur", "season": "Rabi",
                "fertilizer_type": "other", "fertilizer_quantity": 100, "fertilizer_unit": "kg/ha",
                "organic_manure_usage": "yes", "manure_quantity": 3.5, "manure_unit": "t/ha",
                "observed_weather": {"rainfall_mm": 120.0, "temp_avg_c": 20.0},
            },
            crop, region, district,
            prediction_stage="before_sowing",
            prediction_date=date(2026, 11, 1),
            observation_progress_frac=0.0,
        )
        # before_sowing MUST ignore observed_weather completely
        self.assertEqual(row_bs["weather_obs_source"], "missing")
        self.assertEqual(row_bs["weather_obs_rainfall_mm"], "")
        self.assertEqual(row_bs["fertilizer_type"], "npk_complex")
        self.assertAlmostEqual(row_bs["organic_manure_quantity_kg_ha"], 3500.0)
        self.assertNotIn("production_tonnes", row_bs)
        self.assertNotIn("harvested_area_hectares", row_bs)

    def test_04_catalogue_endpoint_returns_50_crops_36_states_746_combos(self):
        res = ml_routes.ml_catalogue()
        self.assertEqual(res["counts"]["crops"], 50)
        self.assertEqual(res["counts"]["states_uts"], 36)
        self.assertEqual(res["counts"]["valid_combinations"], 746)
        self.assertEqual(len(res["crops"]), 50)
        self.assertEqual(len(res["states"]), 36)

    def test_05_recommendation_endpoint_uses_phase2_only(self):
        req = ml_routes.CropRecommendationRequest(
            state="Rajasthan", district="Jaipur", season="Rabi", soil_ph=7.3,
        )
        with patch.object(ml_service, "load_phase3_bundle", side_effect=AssertionError("Yield Prediction model must not be called")):
            res = ml_routes.post_crop_recommendations(req)
        self.assertEqual(res["status"], "ok")
        self.assertEqual(res["model_used"], "phase2_crop_success")
        self.assertGreater(res["total_supported_crops"], 5)
        for item in res["recommendations"]:
            self.assertEqual(item["label"], "Model-estimated productive-harvest likelihood")
            self.assertNotIn("estimated_yield_t_ha", item)

    def test_06_evaluation_endpoint_before_sowing_independent_outputs(self):
        req = ml_routes.CropEvaluationRequest(
            state="Rajasthan", district="Jaipur", season="Rabi",
            crop_id="wheat", prediction_stage="before_sowing", land_area=2.5,
        )
        res = ml_routes.post_crop_evaluations(req)
        self.assertEqual(res["phase2_success"]["status"], "available")
        self.assertEqual(res["phase2_success"]["label"], "Model-estimated productive-harvest likelihood")
        self.assertEqual(res["phase3_yield"]["status"], "available")
        self.assertGreater(res["phase3_yield"]["estimated_yield_t_ha"], 0)
        self.assertAlmostEqual(
            res["phase3_yield"]["estimated_total_production_tonnes"],
            round(res["phase3_yield"]["estimated_yield_t_ha"] * 2.5, 3),
        )

    def test_07_crop_state_season_filtering_no_unsupported_crops(self):
        res = ml_service.recommend_crops({"state": "Kerala", "district": "Idukki", "season": "Rabi"})
        ids = {x["crop_id"] for x in res["recommendations"]}
        self.assertNotIn("apple", ids)
        self.assertNotIn("wheat", ids)

    def test_08_unsupported_crop_rejected(self):
        req = ml_routes.CropEvaluationRequest(
            state="Kerala", district="Idukki", season="Rabi",
            crop_id="apple", prediction_stage="before_sowing",
        )
        with self.assertRaises(HTTPException) as ctx:
            ml_routes.post_crop_evaluations(req)
        self.assertEqual(ctx.exception.status_code, 422)

    def test_09_unsupported_district_rejected(self):
        req = ml_routes.CropRecommendationRequest(
            state="Rajasthan", district="FakeDistrict", season="Rabi",
        )
        with self.assertRaises(HTTPException) as ctx:
            ml_routes.post_crop_recommendations(req)
        self.assertEqual(ctx.exception.status_code, 422)

    def test_10_during_growth_with_valid_sowing_date(self):
        sown = date.today() - timedelta(days=50)
        req = ml_routes.CropEvaluationRequest(
            state="Rajasthan", district="Jaipur", season="Rabi",
            crop_id="wheat", prediction_stage="during_growth", sowing_date=sown,
        )
        res = ml_routes.post_crop_evaluations(req)
        self.assertEqual(res["phase2_success"]["status"], "available")
        self.assertEqual(res["phase3_yield"]["status"], "available")
        self.assertEqual(res["phase3_yield"]["elapsed_growing_days"], 50)
        self.assertGreater(res["phase3_yield"]["observation_progress_frac"], 0.0)

    def test_11_during_growth_missing_sowing_date_keeps_phase2(self):
        req = ml_routes.CropEvaluationRequest(
            state="Rajasthan", district="Jaipur", season="Rabi",
            crop_id="wheat", prediction_stage="during_growth",
        )
        res = ml_routes.post_crop_evaluations(req)
        self.assertEqual(res["phase2_success"]["status"], "available")
        self.assertEqual(res["phase3_yield"]["status"], "unavailable")
        self.assertEqual(res["phase3_yield"]["reason_code"], "sowing_date_required")
        self.assertEqual(
            res["phase3_yield"]["message"],
            "Yield Prediction Unavailable — sowing date required.",
        )

    def test_12_future_sowing_date_rejected(self):
        future = date.today() + timedelta(days=10)
        req = ml_routes.CropEvaluationRequest(
            state="Rajasthan", district="Jaipur", season="Rabi",
            crop_id="wheat", prediction_stage="during_growth", sowing_date=future,
        )
        with self.assertRaises(HTTPException) as ctx:
            ml_routes.post_crop_evaluations(req)
        self.assertEqual(ctx.exception.status_code, 422)

    def test_13_missing_optional_inputs_total_production_null_without_area(self):
        res = ml_service.evaluate_crop({
            "state": "Rajasthan", "district": "Jaipur", "season": "Rabi",
            "crop_id": "mustard", "prediction_stage": "before_sowing",
        })
        self.assertEqual(res["phase2_success"]["status"], "available")
        self.assertEqual(res["phase3_yield"]["status"], "available")
        self.assertIsNone(res["phase3_yield"]["estimated_total_production_tonnes"])
        self.assertIn("soil_ph", res["provenance"]["missing_optional"])

    def test_14_phase2_succeeds_when_phase3_fails(self):
        with patch.object(ml_service, "load_phase3_bundle", side_effect=ml_service.ModelArtifactUnavailable("missing p3")):
            res = ml_service.evaluate_crop({
                "state": "Rajasthan", "district": "Jaipur", "season": "Rabi",
                "crop_id": "wheat", "prediction_stage": "before_sowing",
            })
        self.assertEqual(res["phase2_success"]["status"], "available")
        self.assertEqual(res["phase3_yield"]["status"], "unavailable")
        self.assertIsNone(res["phase3_yield"]["estimated_yield_t_ha"])

    def test_15_phase3_succeeds_when_phase2_fails(self):
        with patch.object(ml_service, "load_phase2_bundle", side_effect=ml_service.ModelArtifactUnavailable("missing p2")):
            res = ml_service.evaluate_crop({
                "state": "Rajasthan", "district": "Jaipur", "season": "Rabi",
                "crop_id": "wheat", "prediction_stage": "before_sowing",
            })
        self.assertEqual(res["phase2_success"]["status"], "unavailable")
        self.assertEqual(res["phase3_yield"]["status"], "available")
        self.assertGreater(res["phase3_yield"]["estimated_yield_t_ha"], 0)

    def test_16_missing_model_artifact_returns_503_on_recommend(self):
        req = ml_routes.CropRecommendationRequest(
            state="Rajasthan", district="Jaipur", season="Rabi",
        )
        with patch.object(ml_service, "PHASE2_MODEL_PATH", Path("/does/not/exist/model.joblib")):
            ml_service.clear_caches()
            with self.assertRaises(HTTPException) as ctx:
                ml_routes.post_crop_recommendations(req)
            self.assertEqual(ctx.exception.status_code, 503)

    def test_17_request_schema_excludes_ec_and_land_area_unit(self):
        fields = set(ml_routes.CropEvaluationRequest.model_fields)
        self.assertNotIn("electrical_conductivity", fields)
        self.assertNotIn("electrical_conductivity_unit", fields)
        self.assertNotIn("land_area_unit", fields)
        self.assertIn("land_area", fields)


if __name__ == "__main__":
    unittest.main()
