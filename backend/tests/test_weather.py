"""Weather routes, provider, geography fallback, and agricultural summary tests.

Calls route handlers and provider methods directly (avoiding TestClient hangs in
the Windows sandbox) while keeping mocked upstream HTTP responses.
"""

from datetime import date, datetime, timedelta, timezone
import unittest
from unittest.mock import patch

from fastapi import HTTPException
import httpx

from app import weather as weather_mod
from app import weather_routes
from app.main import app
from app.weather import (
    ALLOWED_FORECAST_DAYS,
    DEFAULT_FORECAST_DAYS,
    OpenMeteoProvider,
    RequestBudget,
    WeatherRateLimited,
    WeatherUnavailable,
    compute_agricultural_summary,
    get_district_fallback,
    get_weather_catalogue,
    parse_nominatim_address,
    reverse_geocode,
)


class WeatherTests(unittest.TestCase):
    def setUp(self):
        self.provider = OpenMeteoProvider()
        self.response = {
            "latitude": 26.9,
            "longitude": 75.8,
            "timezone": "Asia/Kolkata",
            "hourly": {
                "time": ["2024-07-15T00:00", "2024-07-15T01:00"],
                "temperature_2m": [30, 32],
                "vapour_pressure_deficit": [1.2, 2.0],
                "soil_temperature_0cm": [28.0, 29.0],
                "soil_temperature_6cm": [26.0, 26.5],
                "soil_moisture_0_to_1cm": [0.18, 0.20],
                "soil_moisture_1_to_3cm": [0.22, 0.24],
            },
            "hourly_units": {
                "temperature_2m": "°C",
                "vapour_pressure_deficit": "kPa",
                "soil_temperature_0cm": "°C",
                "soil_temperature_6cm": "°C",
                "soil_moisture_0_to_1cm": "m³/m³",
                "soil_moisture_1_to_3cm": "m³/m³",
            },
            "daily": {
                "time": ["2024-07-15", "2024-07-16"],
                "temperature_2m_max": [36.0, 31.0],
                "temperature_2m_min": [4.5, 18.0],
                "precipitation_sum": [0.4, 5.2],
                "et0_fao_evapotranspiration": [4.2, 3.8],
                "sunshine_duration": [28800, 18000],
            },
            "daily_units": {
                "temperature_2m_max": "°C",
                "temperature_2m_min": "°C",
                "precipitation_sum": "mm",
                "et0_fao_evapotranspiration": "mm",
                "sunshine_duration": "s",
            },
        }
        weather_mod._reverse_cache.clear()

    def test_forecast_defaults_to_7_days_and_caches_per_duration(self):
        self.assertEqual(DEFAULT_FORECAST_DAYS, 7)
        self.assertEqual(ALLOWED_FORECAST_DAYS, (3, 7, 14))
        with patch("app.weather.httpx.get", return_value=httpx.Response(
            200, json=self.response, request=httpx.Request("GET", "https://example.org")
        )) as get:
            first = self.provider.weather(26.9, 75.8, "forecast", None, None)
            second = self.provider.weather(26.9, 75.8, "forecast", None, None, forecast_days=7)
            three_day = self.provider.weather(26.9, 75.8, "forecast", None, None, forecast_days=3)
            fourteen_day = self.provider.weather(26.9, 75.8, "forecast", None, None, forecast_days=14)
        self.assertEqual(get.call_count, 3)
        self.assertEqual(first, second)
        self.assertEqual(first["forecast_days"], 7)
        self.assertEqual(three_day["forecast_days"], 3)
        self.assertEqual(fourteen_day["forecast_days"], 14)
        self.assertEqual(first["data_type"], "forecast")
        self.assertEqual(first["hourly_units"]["temperature_2m"], "°C")
        self.assertIn("current", get.call_args_list[0].kwargs["params"])
        self.assertEqual(get.call_args_list[0].kwargs["params"]["forecast_days"], 7)
        self.assertEqual(get.call_args_list[1].kwargs["params"]["forecast_days"], 3)
        self.assertEqual(get.call_args_list[2].kwargs["params"]["forecast_days"], 14)

    def test_invalid_forecast_duration_rejected(self):
        with self.assertRaises(ValueError):
            self.provider.weather(26.9, 75.8, "forecast", None, None, forecast_days=5)
        with self.assertRaises(HTTPException) as ctx:
            weather_routes.get_weather(26.9, 75.8, mode="forecast", forecast_days=5)
        self.assertEqual(ctx.exception.status_code, 422)

    def test_historical_and_archived_use_different_endpoints_without_forecast_days(self):
        with patch("app.weather.httpx.get", return_value=httpx.Response(
            200, json=self.response, request=httpx.Request("GET", "https://example.org")
        )) as get:
            for mode, host, kind in (
                ("historical", "archive-api", "reanalysis"),
                ("archived_forecast", "historical-forecast-api", "archived_forecast"),
            ):
                result = self.provider.weather(26.9, 75.8, mode, date(2024, 7, 15), date(2024, 7, 15))
                self.assertEqual(result["data_type"], kind)
                self.assertIsNone(result["forecast_days"])
                self.assertIn(host, get.call_args.args[0])
                self.assertEqual(get.call_args.kwargs["params"]["start_date"], "2024-07-15")
                self.assertNotIn("forecast_days", get.call_args.kwargs["params"])

    def test_upstream_429_raises_rate_limited(self):
        with patch("app.weather.httpx.get", return_value=httpx.Response(
            429, text="rate limited", request=httpx.Request("GET", "https://example.org")
        )):
            with self.assertRaises(WeatherRateLimited):
                self.provider.weather(26.9, 75.8, "forecast", None, None)

    def test_invalid_upstream_and_timeout_are_not_cached(self):
        with patch("app.weather.httpx.get", side_effect=[
            httpx.ReadTimeout("timeout"),
            httpx.Response(200, json={"hourly": None}, request=httpx.Request("GET", "https://example.org")),
        ]) as get:
            for _ in range(2):
                with self.assertRaises(WeatherUnavailable):
                    self.provider.weather(26.9, 75.8, "forecast", None, None)
        self.assertEqual(get.call_count, 2)

    def test_incomplete_response_units_missing_does_not_fabricate_agri_values(self):
        payload = {
            "data_type": "forecast",
            "daily": {"time": ["2024-07-15"]},
            "daily_units": {},
            "hourly": {"time": ["2024-07-15T00:00"]},
            "hourly_units": {},
        }
        summary = compute_agricultural_summary(payload)
        self.assertIsNone(summary["rainfall"]["total_mm"])
        self.assertIsNone(summary["rainfall"]["rainy_days"])
        self.assertIsNone(summary["temperature_stress"]["high_temp_days"])
        self.assertIsNone(summary["temperature_stress"]["low_temp_days"])
        self.assertIsNone(summary["et0"]["total_mm"])
        self.assertIsNone(summary["sunshine"]["total_hours"])
        self.assertIsNone(summary["vpd"]["mean_kpa"])
        self.assertEqual(summary["soil"]["temperature"], [])
        self.assertEqual(summary["soil"]["moisture"], [])

    def test_agricultural_summary_calculations_and_separate_soil_depths(self):
        summary = compute_agricultural_summary({**self.response, "data_type": "forecast"})
        self.assertEqual(summary["rainfall"]["total_mm"], 5.6)
        self.assertEqual(summary["rainfall"]["rainy_days"], 1)  # >= 1.0 mm only
        self.assertEqual(summary["rainfall"]["max_daily_mm"], 5.2)
        self.assertEqual(summary["temperature_stress"]["high_temp_days"], 1)  # >= 35°C
        self.assertEqual(summary["temperature_stress"]["low_temp_days"], 1)   # <= 5°C
        self.assertEqual(summary["et0"]["total_mm"], 8.0)
        self.assertEqual(summary["et0"]["avg_daily_mm"], 4.0)
        self.assertEqual(summary["sunshine"]["total_hours"], 13.0)  # (28800+18000)/3600
        self.assertEqual(summary["sunshine"]["avg_daily_hours"], 6.5)
        self.assertEqual(summary["sunshine"]["unit"], "h")
        self.assertEqual(summary["vpd"]["mean_kpa"], 1.6)
        self.assertEqual(summary["vpd"]["max_kpa"], 2.0)

        temp_depths = [m["depth"] for m in summary["soil"]["temperature"]]
        moist_depths = [m["depth"] for m in summary["soil"]["moisture"]]
        self.assertEqual(temp_depths, ["0cm", "6cm"])
        self.assertEqual(moist_depths, ["0–1cm", "1–3cm"])
        self.assertIn("not direct farm", summary["soil"]["note"].lower())

    def test_location_results_are_state_filtered(self):
        response = {"results": [
            {"id": 1, "name": "Jaipur", "admin1": "Rajasthan", "admin2": "Jaipur", "latitude": 26.9, "longitude": 75.8},
            {"id": 2, "name": "Jaipur", "admin1": "Punjab", "latitude": 30, "longitude": 75},
        ]}
        with patch("app.weather.httpx.get", return_value=httpx.Response(
            200, json=response, request=httpx.Request("GET", "https://example.org")
        )):
            self.assertEqual([r["id"] for r in self.provider.locations("Rajasthan", "Jaipur", "Jaipur")], [1])

    def test_weather_catalogue_and_district_fallback_use_verified_sources(self):
        catalogue = get_weather_catalogue()
        self.assertEqual(catalogue["count_states"], 36)
        self.assertGreaterEqual(catalogue["count_districts"], 124)
        self.assertEqual(catalogue["allowed_forecast_days"], [3, 7, 14])
        self.assertEqual(catalogue["default_forecast_days"], 7)

        # Rajasthan prefers GeoNames/Open-Meteo verified CSV coordinates
        rj = get_district_fallback("Rajasthan", "Jaipur")
        self.assertTrue(rj["available"])
        self.assertEqual(rj["label"], "District Center Estimate")
        self.assertIn("GeoNames", rj["source"])
        self.assertIn("limitation", rj)

        # Non-Rajasthan uses region_profiles.json verified reference coordinates
        pb = get_district_fallback("Punjab", "Ludhiana")
        self.assertTrue(pb["available"])
        self.assertEqual(pb["label"], "District Center Estimate")
        self.assertIsInstance(pb["latitude"], float)
        self.assertIsInstance(pb["longitude"], float)

        # Unknown state/district never invents coordinates
        missing_dist = get_district_fallback("Rajasthan", "Nonexistent District")
        self.assertFalse(missing_dist["available"])
        self.assertNotIn("latitude", missing_dist)

        missing_state = get_district_fallback("Atlantis", "Capital")
        self.assertFalse(missing_state["available"])
        self.assertNotIn("latitude", missing_state)

    def test_reverse_geocoding_cache_is_bounded_lru(self):
        with patch("app.weather.httpx.get") as get, patch("app.weather.time.sleep"):
            for i in range(weather_mod._REVERSE_CACHE_MAX + 15):
                get.return_value = httpx.Response(
                    200,
                    json={"address": {"state": "Rajasthan", "state_district": "Jaipur", "city": f"Place{i}"}},
                    request=httpx.Request("GET", "https://example.org"),
                )
                reverse_geocode(20.0 + i * 0.01, 75.0)
        self.assertLessEqual(len(weather_mod._reverse_cache), weather_mod._REVERSE_CACHE_MAX)

    def test_reverse_geocoding_returns_only_upstream_administrative_fields(self):
        response = {"address": {"state": "Rajasthan", "state_district": "Jaipur", "town": "Chomu"}}
        with patch("app.weather.httpx.get", return_value=httpx.Response(
            200, json=response, request=httpx.Request("GET", "https://example.org")
        )) as get:
            result = reverse_geocode(27.167, 75.722)
        self.assertEqual(result, {"state": "Rajasthan", "district": "Jaipur", "place": "Chomu"})
        self.assertIn("CropWiseAI", get.call_args.kwargs["headers"]["User-Agent"])
        self.assertEqual(get.call_args.kwargs["timeout"], 25.0)

    def test_nominatim_indian_city_address_ignores_tehsil_and_colony(self):
        address = {
            "quarter": "Geejgarh Vihar Colony",
            "suburb": "Bais Godam",
            "city": "Jaipur",
            "county": "Jaipur Tehsil",
            "state_district": "Jaipur",
            "state": "Rajasthan",
        }
        self.assertEqual(
            parse_nominatim_address(address),
            {"state": "Rajasthan", "district": "Jaipur", "place": "Jaipur"},
        )

    def test_nominatim_strips_district_suffix_and_uses_city_when_needed(self):
        address = {"state": "Rajasthan", "state_district": "Sikar District", "village": "Khandela"}
        self.assertEqual(
            parse_nominatim_address(address),
            {"state": "Rajasthan", "district": "Sikar", "place": "Khandela"},
        )
        urban = {"state": "Rajasthan", "city": "Udaipur", "county": "Girwa Tehsil"}
        self.assertEqual(
            parse_nominatim_address(urban),
            {"state": "Rajasthan", "district": "Udaipur", "place": "Udaipur"},
        )

    def test_reverse_geocoding_retries_after_timeout(self):
        success = httpx.Response(
            200,
            json={"address": {"state": "Rajasthan", "state_district": "Jaipur", "city": "Jaipur"}},
            request=httpx.Request("GET", "https://example.org"),
        )
        with patch("app.weather.httpx.get", side_effect=[httpx.ReadTimeout("timeout"), success]) as get, \
                patch("app.weather.time.sleep"):
            result = reverse_geocode(26.9124, 75.7873)
        self.assertEqual(result["district"], "Jaipur")
        self.assertEqual(get.call_count, 2)

    def test_budget_rejects_excess(self):
        budget = RequestBudget()
        with self.assertRaises(WeatherRateLimited):
            budget.reserve(401)

    def test_route_validation_error_translation_and_openapi_registration(self):
        paths = set(app.openapi()["paths"].keys())
        self.assertIn("/api/v1/weather", paths)
        self.assertIn("/api/v1/weather/catalogue", paths)
        self.assertIn("/api/v1/weather/district-fallback", paths)
        self.assertIn("/api/v1/weather/locations", paths)
        self.assertIn("/api/v1/weather/reverse-location", paths)

        # Dates disallowed on forecast
        with self.assertRaises(HTTPException) as ctx:
            weather_routes.get_weather(26.0, 75.0, mode="forecast", start_date=date(2024, 1, 1), end_date=date(2024, 1, 2))
        self.assertEqual(ctx.exception.status_code, 422)

        # Over 31-day historical range disallowed
        with self.assertRaises(HTTPException) as ctx:
            weather_routes.get_weather(26.0, 75.0, mode="historical", start_date=date(2024, 1, 1), end_date=date(2024, 3, 1))
        self.assertEqual(ctx.exception.status_code, 422)

        # Today / future date disallowed using IST
        today_ist = datetime.now(timezone(timedelta(hours=5, minutes=30))).date()
        with self.assertRaises(HTTPException) as ctx:
            weather_routes.get_weather(26.0, 75.0, mode="historical", start_date=today_ist, end_date=today_ist)
        self.assertEqual(ctx.exception.status_code, 422)

        # Route delegates and translates provider errors
        with patch("app.weather_routes.weather_provider.weather", side_effect=WeatherUnavailable()):
            with self.assertRaises(HTTPException) as ctx:
                weather_routes.get_weather(26.0, 75.0)
            self.assertEqual(ctx.exception.status_code, 503)

        with patch("app.weather_routes.weather_provider.weather", side_effect=WeatherRateLimited()):
            with self.assertRaises(HTTPException) as ctx:
                weather_routes.get_weather(26.0, 75.0)
            self.assertEqual(ctx.exception.status_code, 429)

        # Catalogue and fallback handlers return verified payloads
        self.assertEqual(weather_routes.weather_catalogue()["count_states"], 36)
        self.assertTrue(weather_routes.weather_district_fallback("Rajasthan", "Jaipur")["available"])
        self.assertFalse(weather_routes.weather_district_fallback("Rajasthan", "UnknownTown")["available"])


if __name__ == "__main__":
    unittest.main()
