import assert from "node:assert/strict";
import test from "node:test";
import {
  ALLOWED_FORECAST_DAYS,
  DEFAULT_FORECAST_DAYS,
  computeAgriculturalSummaryClient,
  degreesToCompass,
  fetchDistrictFallback,
  fetchWeather,
  fetchWeatherCatalogue,
  findWeatherLocations,
  getLocalDateIso,
  reverseWeatherLocation,
  secondsToHours,
  validateHistoricalDateRange,
} from "../src/weather.ts";

test("location lookup sends state, district and place", async (t) => {
  let url;
  t.mock.method(globalThis, "fetch", async (input) => {
    url = new URL(input, "http://localhost");
    return new Response(JSON.stringify([{ id: 1, name: "Jaipur", latitude: 26.9, longitude: 75.8 }]));
  });
  const result = await findWeatherLocations("Rajasthan", "Jaipur", "Jaipur", new AbortController().signal);
  assert.equal(url.pathname, "/api/v1/weather/locations");
  assert.equal(url.searchParams.get("state"), "Rajasthan");
  assert.equal(result[0].name, "Jaipur");
});

test("reverse location lookup sends GPS coordinates to the backend proxy", async (t) => {
  let url;
  t.mock.method(globalThis, "fetch", async (input) => {
    url = new URL(input, "http://localhost");
    return new Response(JSON.stringify({ state: "Rajasthan", district: "Jaipur", place: "Jaipur" }));
  });
  const result = await reverseWeatherLocation(26.9, 75.8);
  assert.equal(url.pathname, "/api/v1/weather/reverse-location");
  assert.equal(url.searchParams.get("latitude"), "26.9");
  assert.equal(result.district, "Jaipur");
});

test("forecast defaults to 7 days and supports 3, 7 and 14 day selections", async (t) => {
  assert.deepEqual(ALLOWED_FORECAST_DAYS, [3, 7, 14]);
  assert.equal(DEFAULT_FORECAST_DAYS, 7);
  const seen = [];
  t.mock.method(globalThis, "fetch", async (input) => {
    const url = new URL(input, "http://localhost");
    seen.push(url.searchParams.get("forecast_days"));
    return new Response(JSON.stringify({
      provider: "Open-Meteo",
      mode: "forecast",
      data_type: "forecast",
      retrieved_at_utc: "2026-01-01T00:00:00Z",
      timezone: "Asia/Kolkata",
      latitude: 26.9,
      longitude: 75.8,
      elevation: 400,
      hourly: { time: [] },
      hourly_units: {},
      daily: { time: [] },
      daily_units: {},
    }));
  });
  const loc = { id: 1, name: "Jaipur", admin1: "Rajasthan", admin2: "Jaipur", admin3: null, latitude: 26.9, longitude: 75.8 };
  const signal = new AbortController().signal;
  await fetchWeather(loc, "forecast", "2026-01-01", signal);
  await fetchWeather(loc, "forecast", "2026-01-01", signal, "2026-01-01", 3);
  await fetchWeather(loc, "forecast", "2026-01-01", signal, "2026-01-01", 14);
  assert.deepEqual(seen, ["7", "3", "14"]);
});

test("historical requests include dates, omit forecast_days, and surface errors", async (t) => {
  let url;
  t.mock.method(globalThis, "fetch", async (input) => {
    url = new URL(input, "http://localhost");
    return new Response("", { status: 429 });
  });
  await assert.rejects(
    fetchWeather({ latitude: 26.9, longitude: 75.8 }, "historical", "2024-07-15", new AbortController().signal),
    /rate/,
  );
  assert.equal(url.searchParams.get("mode"), "historical");
  assert.equal(url.searchParams.get("start_date"), "2024-07-15");
  assert.equal(url.searchParams.get("end_date"), "2024-07-15");
  assert.equal(url.searchParams.has("forecast_days"), false);
});

test("historical weather accepts a bounded date range for daily trends", async (t) => {
  let url;
  t.mock.method(globalThis, "fetch", async (input) => {
    url = new URL(input, "http://localhost");
    return new Response(JSON.stringify({
      provider: "Open-Meteo",
      mode: "historical",
      data_type: "reanalysis",
      retrieved_at_utc: "2025-01-01T00:00:00Z",
      timezone: "Asia/Kolkata",
      latitude: 26.9,
      longitude: 75.8,
      elevation: 400,
      hourly: { time: [] },
      hourly_units: {},
      daily: { time: ["2024-07-01", "2024-07-02"], precipitation_sum: [2, 0] },
      daily_units: { precipitation_sum: "mm" },
    }));
  });
  const result = await fetchWeather(
    { latitude: 26.9, longitude: 75.8 },
    "historical",
    "2024-07-01",
    new AbortController().signal,
    "2024-07-02",
  );
  assert.equal(url.searchParams.get("start_date"), "2024-07-01");
  assert.equal(url.searchParams.get("end_date"), "2024-07-02");
  assert.deepEqual(result.daily.precipitation_sum, [2, 0]);
});

test("weather catalogue and district fallback endpoints are called correctly", async (t) => {
  const urls = [];
  t.mock.method(globalThis, "fetch", async (input) => {
    const url = new URL(input, "http://localhost");
    urls.push(url.pathname + url.search);
    if (url.pathname.endsWith("/catalogue")) {
      return new Response(JSON.stringify({
        states: [],
        allowed_forecast_days: [3, 7, 14],
        default_forecast_days: 7,
        count_states: 36,
        count_districts: 124,
      }));
    }
    return new Response(JSON.stringify({
      available: true,
      label: "District Center Estimate",
      state: "Rajasthan",
      district: "Jaipur",
      latitude: 26.9196,
      longitude: 75.7878,
    }));
  });
  const cat = await fetchWeatherCatalogue();
  assert.equal(cat.count_states, 36);
  const fb = await fetchDistrictFallback("Rajasthan", "Jaipur");
  assert.equal(fb.available, true);
  assert.equal(fb.label, "District Center Estimate");
  assert.equal(urls[0], "/api/v1/weather/catalogue");
  assert.equal(urls[1], "/api/v1/weather/district-fallback?state=Rajasthan&district=Jaipur");
});

test("unit conversion, compass direction, and date helpers work in EN and HI", () => {
  assert.equal(secondsToHours(3600), 1);
  assert.equal(secondsToHours(27000), 7.5);
  assert.equal(secondsToHours(null), null);
  assert.equal(secondsToHours(-10), null);

  assert.equal(degreesToCompass(0, "en"), "N (0°)");
  assert.equal(degreesToCompass(90, "en"), "E (90°)");
  assert.equal(degreesToCompass(225, "hi"), "द-प (225°)");
  assert.equal(degreesToCompass(undefined, "en"), "—");

  assert.match(getLocalDateIso(0, "Asia/Kolkata"), /^\d{4}-\d{2}-\d{2}$/);
  assert.equal(validateHistoricalDateRange("2024-07-01", "2024-07-31", "historical", "2026-01-01"), true);
  assert.equal(validateHistoricalDateRange("2024-07-01", "2024-08-05", "historical", "2026-01-01"), false);
  assert.equal(validateHistoricalDateRange("2026-01-01", "2026-01-01", "historical", "2026-01-01"), false);
  assert.equal(validateHistoricalDateRange("2021-12-31", "2021-12-31", "archived_forecast", "2026-01-01"), false);
});

test("client agricultural summary keeps soil depths separate and preserves nulls", () => {
  const full = computeAgriculturalSummaryClient({
    provider: "Open-Meteo",
    mode: "forecast",
    data_type: "forecast",
    retrieved_at_utc: "2026-01-01T00:00:00Z",
    timezone: "Asia/Kolkata",
    latitude: 26.9,
    longitude: 75.8,
    elevation: 400,
    hourly: {
      time: ["2026-01-01T00:00", "2026-01-01T01:00"],
      vapour_pressure_deficit: [1.0, 2.0],
      soil_temperature_0cm: [20, 22],
      soil_temperature_6cm: [18, 19],
      soil_moisture_0_to_1cm: [0.15, 0.17],
      soil_moisture_1_to_3cm: [0.21, 0.23],
    },
    hourly_units: {
      vapour_pressure_deficit: "kPa",
      soil_temperature_0cm: "°C",
      soil_temperature_6cm: "°C",
      soil_moisture_0_to_1cm: "m³/m³",
      soil_moisture_1_to_3cm: "m³/m³",
    },
    daily: {
      time: ["2026-01-01", "2026-01-02"],
      precipitation_sum: [0.5, 4.5],
      temperature_2m_max: [36, 30],
      temperature_2m_min: [4, 15],
      et0_fao_evapotranspiration: [3.5, 4.5],
      sunshine_duration: [21600, 14400],
    },
    daily_units: {
      precipitation_sum: "mm",
      temperature_2m_max: "°C",
      temperature_2m_min: "°C",
      et0_fao_evapotranspiration: "mm",
      sunshine_duration: "s",
    },
  });
  assert.equal(full.rainfall.total_mm, 5);
  assert.equal(full.rainfall.rainy_days, 1);
  assert.equal(full.temperature_stress.high_temp_days, 1);
  assert.equal(full.temperature_stress.low_temp_days, 1);
  assert.equal(full.et0.total_mm, 8);
  assert.equal(full.sunshine.total_hours, 10);
  assert.equal(full.vpd.mean_kpa, 1.5);
  assert.deepEqual(full.soil.temperature.map((x) => x.depth), ["0cm", "6cm"]);
  assert.deepEqual(full.soil.moisture.map((x) => x.depth), ["0–1cm", "1–3cm"]);

  const empty = computeAgriculturalSummaryClient({
    provider: "Open-Meteo",
    mode: "forecast",
    data_type: "forecast",
    retrieved_at_utc: "2026-01-01T00:00:00Z",
    timezone: "Asia/Kolkata",
    latitude: 26.9,
    longitude: 75.8,
    elevation: 400,
    hourly: { time: [] },
    hourly_units: {},
    daily: { time: [] },
    daily_units: {},
  });
  assert.equal(empty.rainfall.total_mm, null);
  assert.equal(empty.et0.total_mm, null);
  assert.equal(empty.sunshine.total_hours, null);
  assert.equal(empty.vpd.mean_kpa, null);
});
