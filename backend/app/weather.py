"""Weather provider interface, Open-Meteo adapter, geography fallback, and agri summaries."""

from collections import OrderedDict, deque
import csv
from datetime import date, datetime, timedelta, timezone
from functools import lru_cache
import json
import math
from pathlib import Path
from threading import Lock
import threading
import time
from time import monotonic
from typing import Any, Literal, Protocol

import httpx

WeatherMode = Literal["forecast", "historical", "archived_forecast"]
ALLOWED_FORECAST_DAYS: tuple[int, ...] = (3, 7, 14)
DEFAULT_FORECAST_DAYS = 7

HIGH_TEMP_STRESS_C = 35.0
LOW_TEMP_STRESS_C = 5.0
RAINY_DAY_THRESHOLD_MM = 1.0

PROJECT_ROOT = Path(__file__).resolve().parents[2]
REGION_PROFILES_PATH = PROJECT_ROOT / "data" / "synthetic_india_v1" / "region_profiles.json"
RAJASTHAN_COORDS_PATH = PROJECT_ROOT / "research" / "rajasthan_wheat_district_coordinates.csv"

FORECAST_HOURLY = (
    "temperature_2m", "apparent_temperature", "dew_point_2m", "relative_humidity_2m",
    "precipitation", "rain", "showers", "precipitation_probability", "vapour_pressure_deficit",
    "wind_speed_10m", "wind_direction_10m", "wind_gusts_10m", "shortwave_radiation",
    "direct_radiation", "diffuse_radiation", "direct_normal_irradiance", "uv_index",
    "et0_fao_evapotranspiration", "cloud_cover", "pressure_msl", "surface_pressure", "weather_code",
    "soil_temperature_0cm", "soil_temperature_6cm", "soil_temperature_18cm", "soil_temperature_54cm",
    "soil_moisture_0_to_1cm", "soil_moisture_1_to_3cm", "soil_moisture_3_to_9cm",
    "soil_moisture_9_to_27cm", "soil_moisture_27_to_81cm", "sunshine_duration",
)
HISTORICAL_HOURLY = tuple(
    value for value in FORECAST_HOURLY[:22]
    if value not in ("showers", "precipitation_probability", "uv_index")
) + (
    "soil_temperature_0_to_7cm", "soil_temperature_7_to_28cm", "soil_temperature_28_to_100cm",
    "soil_temperature_100_to_255cm", "soil_moisture_0_to_7cm", "soil_moisture_7_to_28cm",
    "soil_moisture_28_to_100cm", "soil_moisture_100_to_255cm", "sunshine_duration",
)
FORECAST_DAILY = (
    "weather_code", "temperature_2m_max", "temperature_2m_min", "apparent_temperature_max",
    "apparent_temperature_min", "precipitation_sum", "rain_sum", "precipitation_hours",
    "precipitation_probability_max", "precipitation_probability_mean", "precipitation_probability_min",
    "wind_speed_10m_max", "wind_gusts_10m_max", "wind_direction_10m_dominant",
    "shortwave_radiation_sum", "sunshine_duration", "uv_index_max", "et0_fao_evapotranspiration",
)
HISTORICAL_DAILY = tuple(
    value for value in FORECAST_DAILY if not value.startswith(("precipitation_probability", "uv_index"))
)
CURRENT = FORECAST_HOURLY


class WeatherUnavailable(Exception):
    """The provider could not supply a usable response."""


class WeatherRateLimited(WeatherUnavailable):
    """The local request budget or upstream rate limit has been reached."""


class WeatherProvider(Protocol):
    def weather(self, latitude: float, longitude: float, mode: WeatherMode,
                start: date | None, end: date | None, forecast_days: int = DEFAULT_FORECAST_DAYS) -> dict: ...

    def locations(self, state: str, district: str, name: str) -> list[dict]: ...


class RequestBudget:
    """Conservative per-process rolling limits for the free API."""

    def __init__(self):
        self._calls = deque()
        self._lock = Lock()

    def reserve(self, cost: int) -> None:
        now = monotonic()
        with self._lock:
            while self._calls and self._calls[0][0] <= now - 86400:
                self._calls.popleft()
            for seconds, limit in ((60, 400), (3600, 3000), (86400, 6000)):
                if cost + sum(n for timestamp, n in self._calls if timestamp > now - seconds) > limit:
                    raise WeatherRateLimited()
            self._calls.append((now, cost))


def _finite_numbers(values: Any) -> list[float]:
    if not isinstance(values, list):
        return []
    out: list[float] = []
    for item in values:
        if isinstance(item, (int, float)) and not isinstance(item, bool) and math.isfinite(item):
            out.append(float(item))
    return out


def compute_agricultural_summary(payload: dict[str, Any]) -> dict[str, Any]:
    """Derive farmer-readable agricultural indicators strictly from returned arrays.

    Never fabricates missing measurements and never merges different soil depths.
    """
    daily = payload.get("daily") or {}
    daily_units = payload.get("daily_units") or {}
    hourly = payload.get("hourly") or {}
    hourly_units = payload.get("hourly_units") or {}

    # Rainfall summary
    rain_vals = _finite_numbers(daily.get("precipitation_sum"))
    rain_summary: dict[str, Any] = {
        "total_mm": round(sum(rain_vals), 1) if rain_vals else None,
        "rainy_days": sum(1 for v in rain_vals if v >= RAINY_DAY_THRESHOLD_MM) if rain_vals else None,
        "max_daily_mm": round(max(rain_vals), 1) if rain_vals else None,
        "rainy_day_threshold_mm": RAINY_DAY_THRESHOLD_MM,
        "unit": daily_units.get("precipitation_sum") or "mm",
        "days_with_data": len(rain_vals),
    }

    # Temperature stress summary (transparent general thresholds, NOT crop-specific damage claims)
    tmax_vals = _finite_numbers(daily.get("temperature_2m_max"))
    tmin_vals = _finite_numbers(daily.get("temperature_2m_min"))
    temp_dates = daily.get("time") if isinstance(daily.get("time"), list) else []
    high_days = sum(1 for v in tmax_vals if v >= HIGH_TEMP_STRESS_C) if tmax_vals else None
    low_days = sum(1 for v in tmin_vals if v <= LOW_TEMP_STRESS_C) if tmin_vals else None
    temp_stress: dict[str, Any] = {
        "high_temp_days": high_days,
        "low_temp_days": low_days,
        "max_c": round(max(tmax_vals), 1) if tmax_vals else None,
        "min_c": round(min(tmin_vals), 1) if tmin_vals else None,
        "high_threshold_c": HIGH_TEMP_STRESS_C,
        "low_threshold_c": LOW_TEMP_STRESS_C,
        "unit": daily_units.get("temperature_2m_max") or daily_units.get("temperature_2m_min") or "°C",
        "days_with_data": max(len(tmax_vals), len(tmin_vals)) if (tmax_vals or tmin_vals) else 0,
        "days_total": len(temp_dates),
    }

    # Reference evapotranspiration (ET0)
    et0_vals = _finite_numbers(daily.get("et0_fao_evapotranspiration"))
    et0_summary: dict[str, Any] = {
        "total_mm": round(sum(et0_vals), 2) if et0_vals else None,
        "avg_daily_mm": round(sum(et0_vals) / len(et0_vals), 2) if et0_vals else None,
        "unit": daily_units.get("et0_fao_evapotranspiration") or "mm",
        "days_with_data": len(et0_vals),
    }

    # Sunshine duration converted from seconds to hours
    sun_vals = _finite_numbers(daily.get("sunshine_duration"))
    sun_unit_raw = str(daily_units.get("sunshine_duration") or "s").strip().lower()
    divisor = 3600.0 if sun_unit_raw in ("s", "sec", "seconds") else 1.0
    sun_hours = [v / divisor for v in sun_vals]
    sunshine_summary: dict[str, Any] = {
        "total_hours": round(sum(sun_hours), 1) if sun_hours else None,
        "avg_daily_hours": round(sum(sun_hours) / len(sun_hours), 1) if sun_hours else None,
        "unit": "h",
        "days_with_data": len(sun_hours),
    }

    # Vapour pressure deficit (VPD)
    vpd_vals = _finite_numbers(hourly.get("vapour_pressure_deficit"))
    vpd_summary: dict[str, Any] = {
        "mean_kpa": round(sum(vpd_vals) / len(vpd_vals), 2) if vpd_vals else None,
        "max_kpa": round(max(vpd_vals), 2) if vpd_vals else None,
        "unit": hourly_units.get("vapour_pressure_deficit") or "kPa",
        "hours_with_data": len(vpd_vals),
    }

    # Soil temperature & moisture kept strictly separated by exact modelled depth
    soil_temperature: list[dict[str, Any]] = []
    soil_moisture: list[dict[str, Any]] = []
    for key, raw_series in hourly.items():
        if key.startswith("soil_temperature_"):
            nums = _finite_numbers(raw_series)
            if not nums:
                continue
            depth = key.removeprefix("soil_temperature_").replace("_to_", "–")
            soil_temperature.append({
                "key": key,
                "depth": depth,
                "latest": round(nums[-1], 2),
                "mean": round(sum(nums) / len(nums), 2),
                "unit": hourly_units.get(key) or "°C",
                "hours_with_data": len(nums),
            })
        elif key.startswith("soil_moisture_"):
            nums = _finite_numbers(raw_series)
            if not nums:
                continue
            depth = key.removeprefix("soil_moisture_").replace("_to_", "–")
            soil_moisture.append({
                "key": key,
                "depth": depth,
                "latest": round(nums[-1], 3),
                "mean": round(sum(nums) / len(nums), 3),
                "unit": hourly_units.get(key) or "m³/m³",
                "hours_with_data": len(nums),
            })

    return {
        "data_type": payload.get("data_type"),
        "rainfall": rain_summary,
        "temperature_stress": temp_stress,
        "et0": et0_summary,
        "sunshine": sunshine_summary,
        "vpd": vpd_summary,
        "soil": {
            "temperature": soil_temperature,
            "moisture": soil_moisture,
            "note": "Model-grid soil estimates, not direct farm soil measurements. Depths are kept separate.",
        },
    }


class OpenMeteoProvider:
    name = "Open-Meteo"
    endpoints = {
        "forecast": "https://api.open-meteo.com/v1/forecast",
        "historical": "https://archive-api.open-meteo.com/v1/archive",
        "archived_forecast": "https://historical-forecast-api.open-meteo.com/v1/forecast",
    }

    def __init__(self):
        self._budget = RequestBudget()
        self._cache: OrderedDict[tuple, tuple[float, dict, str]] = OrderedDict()
        self._lock = Lock()

    def _get(self, url: str, params: dict, ttl: int, cost: int = 1) -> tuple[dict, str]:
        key = (url, tuple(sorted(params.items())))
        now = monotonic()
        with self._lock:
            cached = self._cache.get(key)
            if cached and cached[0] > now:
                self._cache.move_to_end(key)
                return cached[1], cached[2]
        self._budget.reserve(cost)
        try:
            response = httpx.get(url, params=params, timeout=12.0)
            if response.status_code == 429:
                raise WeatherRateLimited()
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict) or data.get("error"):
                raise ValueError("Invalid response")
            if "geocoding-api" not in url and any(
                not isinstance(data.get(section), dict)
                or not isinstance(data[section].get("time"), list)
                or any(not isinstance(values, list) for values in data[section].values())
                for section in ("hourly", "daily")
            ):
                raise ValueError("Invalid weather series")
            if "geocoding-api" not in url and any(
                k in data and not isinstance(data[k], dict)
                for k in ("current", "current_units", "hourly_units", "daily_units")
            ):
                raise ValueError("Invalid weather metadata")
            if "geocoding-api" in url and not isinstance(data.get("results", []), list):
                raise ValueError("Invalid location results")
        except WeatherRateLimited:
            raise
        except (httpx.HTTPError, ValueError) as exc:
            raise WeatherUnavailable() from exc
        retrieved_at = datetime.now(timezone.utc).isoformat()
        with self._lock:
            self._cache[key] = (monotonic() + ttl, data, retrieved_at)
            self._cache.move_to_end(key)
            while len(self._cache) > 64:
                self._cache.popitem(last=False)
        return data, retrieved_at

    def weather(self, latitude: float, longitude: float, mode: WeatherMode,
                start: date | None, end: date | None, forecast_days: int = DEFAULT_FORECAST_DAYS) -> dict:
        if mode == "forecast" and forecast_days not in ALLOWED_FORECAST_DAYS:
            raise ValueError(f"forecast_days must be one of {ALLOWED_FORECAST_DAYS}.")
        historical = mode == "historical"
        hourly = HISTORICAL_HOURLY if historical else FORECAST_HOURLY
        daily = HISTORICAL_DAILY if historical else FORECAST_DAILY
        params: dict[str, Any] = {
            "latitude": latitude, "longitude": longitude, "timezone": "auto",
            "wind_speed_unit": "ms", "hourly": ",".join(hourly), "daily": ",".join(daily),
        }
        if mode == "forecast":
            params.update(current=",".join(CURRENT), forecast_days=forecast_days)
            days = forecast_days
            ttl = 600
        else:
            params.update(start_date=start.isoformat(), end_date=end.isoformat())
            days = (end - start).days + 1
            ttl = 21600
        # Open-Meteo counts large requests as multiple calls. Reserve conservatively.
        var_count = len(hourly) + len(daily) + (len(CURRENT) if mode == "forecast" else 0)
        cost = math.ceil(var_count / 10) * math.ceil(days / 7)
        data, retrieved_at = self._get(self.endpoints[mode], params, ttl, cost)
        if not isinstance(data.get("hourly"), dict) or not isinstance(data.get("daily"), dict):
            raise WeatherUnavailable()
        result: dict[str, Any] = {
            "provider": self.name,
            "mode": mode,
            "data_type": {
                "forecast": "forecast",
                "historical": "reanalysis",
                "archived_forecast": "archived_forecast",
            }[mode],
            "forecast_days": forecast_days if mode == "forecast" else None,
            "retrieved_at_utc": retrieved_at,
            "timezone": data.get("timezone"),
            "latitude": data.get("latitude"),
            "longitude": data.get("longitude"),
            "elevation": data.get("elevation"),
            **{
                key: data[key]
                for key in ("current", "current_units", "hourly", "hourly_units", "daily", "daily_units")
                if key in data
            },
        }
        result["agricultural_summary"] = compute_agricultural_summary(result)
        return result

    def locations(self, state: str, district: str, name: str) -> list[dict]:
        data, _ = self._get(
            "https://geocoding-api.open-meteo.com/v1/search",
            {"name": name, "countryCode": "IN", "language": "en", "count": 30},
            86400,
        )
        results = []
        for item in data.get("results", []):
            if not isinstance(item, dict) or str(item.get("admin1", "")).casefold() != state.casefold():
                continue
            if district.casefold() not in (str(item.get("admin2") or "").casefold(),
                                           str(item.get("admin3") or "").casefold()):
                continue
            if not isinstance(item.get("latitude"), (int, float)) or not isinstance(item.get("longitude"), (int, float)):
                continue
            results.append({
                key: item.get(key)
                for key in ("id", "name", "admin1", "admin2", "admin3", "latitude", "longitude")
            })
        results.sort(key=lambda item: (
            str(item.get("admin2") or "").casefold() != district.casefold(),
            str(item.get("name") or "").casefold(),
            str(item.get("id")),
        ))
        return results


weather_provider: WeatherProvider = OpenMeteoProvider()


@lru_cache(maxsize=1)
def load_weather_geography_catalogue() -> dict[str, Any]:
    """Load verified Indian state/district coordinates from existing project files."""
    states_map: dict[str, dict[str, Any]] = {}

    if REGION_PROFILES_PATH.exists():
        raw_regions = json.loads(REGION_PROFILES_PATH.read_text(encoding="utf-8")).get("regions", [])
        for r in raw_regions:
            state = r["state"]
            districts: dict[str, dict[str, Any]] = {}
            for d in r.get("districts", []):
                if len(d) >= 3:
                    districts[d[0].casefold()] = {
                        "name": d[0],
                        "place_proxy": d[0],
                        "latitude": float(d[1]),
                        "longitude": float(d[2]),
                        "coordinate_type": "district_center_estimate",
                        "source": "CropWise reference district coordinates (region_profiles.json)",
                    }
            states_map[state.casefold()] = {
                "state": state,
                "iso_code": r.get("iso_code", ""),
                "districts": districts,
            }

    # Prefer GeoNames/Open-Meteo verified Rajasthan city/headquarters proxies when available
    if RAJASTHAN_COORDS_PATH.exists():
        rj_entry = states_map.setdefault("rajasthan", {"state": "Rajasthan", "iso_code": "IN-RJ", "districts": {}})
        with RAJASTHAN_COORDS_PATH.open(encoding="utf-8-sig", newline="") as f:
            for row in csv.DictReader(f):
                label = (row.get("des_district_label") or "").strip()
                lat_s = (row.get("latitude") or "").strip()
                lon_s = (row.get("longitude") or "").strip()
                if not label or not lat_s or not lon_s:
                    continue
                try:
                    lat, lon = float(lat_s), float(lon_s)
                except ValueError:
                    continue
                if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                    continue
                rj_entry["districts"][label.casefold()] = {
                    "name": label,
                    "place_proxy": (row.get("place_proxy") or label).strip(),
                    "latitude": lat,
                    "longitude": lon,
                    "coordinate_type": "city/headquarters proxy",
                    "source": (row.get("source") or "Open-Meteo Geocoding API / GeoNames PPL").strip(),
                }

    states_out = []
    for entry in sorted(states_map.values(), key=lambda x: x["state"]):
        states_out.append({
            "state": entry["state"],
            "iso_code": entry["iso_code"],
            "districts": sorted(entry["districts"].values(), key=lambda d: d["name"]),
        })
    return {"states": states_out, "states_map": states_map}


def get_weather_catalogue() -> dict[str, Any]:
    cat = load_weather_geography_catalogue()
    return {
        "states": cat["states"],
        "allowed_forecast_days": list(ALLOWED_FORECAST_DAYS),
        "default_forecast_days": DEFAULT_FORECAST_DAYS,
        "count_states": len(cat["states"]),
        "count_districts": sum(len(s["districts"]) for s in cat["states"]),
    }


def get_district_fallback(state: str, district: str) -> dict[str, Any]:
    """Return verified district-center fallback coordinates, or available=False."""
    s_clean = " ".join((state or "").split()).strip()
    d_clean = " ".join((district or "").split()).strip()
    cat = load_weather_geography_catalogue()
    st_entry = cat["states_map"].get(s_clean.casefold())
    if not st_entry:
        return {
            "available": False,
            "state": s_clean,
            "district": d_clean,
            "reason": "No verified district-center coordinates are available for this state.",
        }
    dist_entry = st_entry["districts"].get(d_clean.casefold())
    if not dist_entry:
        return {
            "available": False,
            "state": st_entry["state"],
            "district": d_clean,
            "reason": "No verified district-center coordinates are available for this district. Enter coordinates manually.",
        }
    return {
        "available": True,
        "label": "District Center Estimate",
        "state": st_entry["state"],
        "district": dist_entry["name"],
        "place_proxy": dist_entry["place_proxy"],
        "latitude": dist_entry["latitude"],
        "longitude": dist_entry["longitude"],
        "coordinate_type": dist_entry["coordinate_type"],
        "source": dist_entry["source"],
        "limitation": (
            "District-center estimate only — model-grid weather at this point may differ from "
            "conditions at an individual rural farm."
        ),
    }


# Bounded LRU reverse-geocoding cache
_REVERSE_CACHE_MAX = 256
_reverse_cache: OrderedDict[tuple[float, float], dict] = OrderedDict()
_reverse_lock = threading.Lock()
_reverse_last_request = 0.0
_ADMIN_SUFFIXES = (" district", " zila", " zilla", " tehsil", " tahsil", " taluk", " taluka")
_PLACE_KEYS = ("village", "hamlet", "town", "municipality", "city", "suburb", "neighbourhood", "quarter")
_NOMINATIM_HEADERS = {
    "User-Agent": "CropWiseAI/1.0 (agricultural decision-support prototype)",
    "Accept-Language": "en",
}


def _clean_admin_name(value: object) -> str | None:
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    if not text:
        return None
    folded = text.casefold()
    for suffix in _ADMIN_SUFFIXES:
        if folded.endswith(suffix):
            text = text[: -len(suffix)].strip(" ,")
            break
    return text or None


def parse_nominatim_address(address: dict) -> dict:
    """Map Nominatim address fields to State, District and a farm-readable place."""
    place = next((name for key in _PLACE_KEYS if (name := _clean_admin_name(address.get(key)))), None)
    district = (
        _clean_admin_name(address.get("state_district"))
        or _clean_admin_name(address.get("district"))
        or _clean_admin_name(address.get("city"))
        or _clean_admin_name(address.get("county"))
    )
    return {
        "state": _clean_admin_name(address.get("state")),
        "district": district,
        "place": place,
    }


def reverse_geocode(latitude: float, longitude: float) -> dict:
    """Resolve one user-requested GPS point through public OSM Nominatim."""
    global _reverse_last_request
    key = (round(latitude, 5), round(longitude, 5))
    with _reverse_lock:
        if key in _reverse_cache:
            _reverse_cache.move_to_end(key)
            return _reverse_cache[key]
        delay = 1.0 - (time.monotonic() - _reverse_last_request)
        if delay > 0:
            time.sleep(delay)
        last_error: Exception | None = None
        result = None
        for attempt in range(2):
            if attempt:
                time.sleep(1.0)
            try:
                response = httpx.get(
                    "https://nominatim.openstreetmap.org/reverse",
                    params={"format": "jsonv2", "lat": latitude, "lon": longitude, "zoom": 14, "addressdetails": 1},
                    headers=_NOMINATIM_HEADERS,
                    timeout=25.0,
                )
                _reverse_last_request = time.monotonic()
                response.raise_for_status()
                result = response.json()
                break
            except (httpx.HTTPError, ValueError) as exc:
                last_error = exc
                _reverse_last_request = time.monotonic()
        if result is None:
            raise WeatherUnavailable("Reverse geocoding unavailable") from last_error
        resolved = parse_nominatim_address(result.get("address") or {})
        _reverse_cache[key] = resolved
        _reverse_cache.move_to_end(key)
        while len(_reverse_cache) > _REVERSE_CACHE_MAX:
            _reverse_cache.popitem(last=False)
        return resolved
