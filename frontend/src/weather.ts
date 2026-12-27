export type WeatherMode = "forecast" | "historical" | "archived_forecast";
export type ForecastDays = 3 | 7 | 14;
export const ALLOWED_FORECAST_DAYS: ForecastDays[] = [3, 7, 14];
export const DEFAULT_FORECAST_DAYS: ForecastDays = 7;

export type WeatherValue = number | string | null;
export type WeatherSeries = Record<string, WeatherValue[]>;

export interface WeatherLocation {
  id: number | string;
  name: string;
  admin1: string | null;
  admin2: string | null;
  admin3: string | null;
  latitude: number;
  longitude: number;
  isDistrictEstimate?: boolean;
  source?: string;
}

export interface WeatherDistrictOption {
  name: string;
  place_proxy: string;
  latitude: number;
  longitude: number;
  coordinate_type: string;
  source: string;
}

export interface WeatherStateOption {
  state: string;
  iso_code: string;
  districts: WeatherDistrictOption[];
}

export interface WeatherCatalogue {
  states: WeatherStateOption[];
  allowed_forecast_days: number[];
  default_forecast_days: number;
  count_states: number;
  count_districts: number;
}

export interface DistrictFallbackResponse {
  available: boolean;
  label?: string;
  state: string;
  district: string;
  place_proxy?: string;
  latitude?: number;
  longitude?: number;
  coordinate_type?: string;
  source?: string;
  limitation?: string;
  reason?: string;
}

export interface SoilDepthMetric {
  key: string;
  depth: string;
  latest: number;
  mean: number;
  unit: string;
  hours_with_data: number;
}

export interface AgriculturalSummary {
  data_type?: string | null;
  rainfall: {
    total_mm: number | null;
    rainy_days: number | null;
    max_daily_mm: number | null;
    rainy_day_threshold_mm: number;
    unit: string;
    days_with_data: number;
  };
  temperature_stress: {
    high_temp_days: number | null;
    low_temp_days: number | null;
    max_c: number | null;
    min_c: number | null;
    high_threshold_c: number;
    low_threshold_c: number;
    unit: string;
    days_with_data: number;
    days_total?: number;
  };
  et0: {
    total_mm: number | null;
    avg_daily_mm: number | null;
    unit: string;
    days_with_data: number;
  };
  sunshine: {
    total_hours: number | null;
    avg_daily_hours: number | null;
    unit: string;
    days_with_data: number;
  };
  vpd: {
    mean_kpa: number | null;
    max_kpa: number | null;
    unit: string;
    hours_with_data: number;
  };
  soil: {
    temperature: SoilDepthMetric[];
    moisture: SoilDepthMetric[];
    note: string;
  };
}

export interface WeatherData {
  provider: string;
  mode: WeatherMode;
  data_type: "forecast" | "reanalysis" | "archived_forecast";
  forecast_days?: number | null;
  retrieved_at_utc: string;
  timezone: string;
  latitude: number;
  longitude: number;
  elevation: number | null;
  current?: Record<string, WeatherValue>;
  current_units?: Record<string, string>;
  hourly: WeatherSeries;
  hourly_units: Record<string, string>;
  daily: WeatherSeries;
  daily_units: Record<string, string>;
  agricultural_summary?: AgriculturalSummary;
}

export function secondsToHours(seconds: WeatherValue | undefined): number | null {
  if (typeof seconds !== "number" || !Number.isFinite(seconds) || seconds < 0) return null;
  return Math.round((seconds / 3600) * 10) / 10;
}

const COMPASS_EN = ["N", "NE", "E", "SE", "S", "SW", "W", "NW"];
const COMPASS_HI = ["उत्तर", "उ-पू", "पूर्व", "द-पू", "दक्षिण", "द-प", "पश्चिम", "उ-प"];

export function degreesToCompass(degrees: WeatherValue | undefined, language: "en" | "hi" = "en"): string {
  if (typeof degrees !== "number" || !Number.isFinite(degrees)) return "—";
  const normalized = ((degrees % 360) + 360) % 360;
  const idx = Math.round(normalized / 45) % 8;
  const label = language === "hi" ? COMPASS_HI[idx] : COMPASS_EN[idx];
  return `${label} (${Math.round(normalized)}°)`;
}

/** Return YYYY-MM-DD in Asia/Kolkata (or specified IANA timezone) with optional day offset. */
export function getLocalDateIso(offsetDays = 0, timeZone = "Asia/Kolkata"): string {
  const target = new Date(Date.now() + offsetDays * 86400000);
  try {
    const parts = new Intl.DateTimeFormat("en-CA", {
      timeZone,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    }).formatToParts(target);
    const y = parts.find((p) => p.type === "year")?.value;
    const m = parts.find((p) => p.type === "month")?.value;
    const d = parts.find((p) => p.type === "day")?.value;
    if (y && m && d) return `${y}-${m}-${d}`;
  } catch { /* fallback below */ }
  const ist = new Date(target.getTime() + 5.5 * 3600 * 1000);
  return ist.toISOString().slice(0, 10);
}

export function validateHistoricalDateRange(
  startDate: string,
  endDate: string,
  mode: WeatherMode,
  todayIso = getLocalDateIso(0),
): boolean {
  if (mode === "forecast") return true;
  if (!startDate || !endDate) return false;
  const start = new Date(`${startDate}T00:00:00Z`).getTime();
  const end = new Date(`${endDate}T00:00:00Z`).getTime();
  const today = new Date(`${todayIso}T00:00:00Z`).getTime();
  const earliest = new Date(`${mode === "historical" ? "1940-01-01" : "2022-01-01"}T00:00:00Z`).getTime();
  if (!Number.isFinite(start) || !Number.isFinite(end) || !Number.isFinite(today)) return false;
  if (start < earliest || end >= today || end < start) return false;
  return (end - start) / 86400000 <= 30;
}

function finiteNums(values: WeatherValue[] | undefined): number[] {
  return (values ?? []).filter((v): v is number => typeof v === "number" && Number.isFinite(v));
}

export function computeAgriculturalSummaryClient(data: WeatherData): AgriculturalSummary {
  const rain = finiteNums(data.daily?.precipitation_sum);
  const tmax = finiteNums(data.daily?.temperature_2m_max);
  const tmin = finiteNums(data.daily?.temperature_2m_min);
  const et0 = finiteNums(data.daily?.et0_fao_evapotranspiration);
  const sunRaw = finiteNums(data.daily?.sunshine_duration);
  const sunUnit = String(data.daily_units?.sunshine_duration ?? "s").toLowerCase();
  const sunHours = sunRaw.map((v) => (sunUnit === "s" || sunUnit === "sec" || sunUnit === "seconds" ? v / 3600 : v));
  const vpd = finiteNums(data.hourly?.vapour_pressure_deficit);

  const soilTemp: SoilDepthMetric[] = [];
  const soilMoist: SoilDepthMetric[] = [];
  for (const [key, series] of Object.entries(data.hourly ?? {})) {
    if (key.startsWith("soil_temperature_")) {
      const nums = finiteNums(series);
      if (!nums.length) continue;
      soilTemp.push({
        key,
        depth: key.replace("soil_temperature_", "").replaceAll("_to_", "–"),
        latest: Math.round(nums[nums.length - 1] * 100) / 100,
        mean: Math.round((nums.reduce((a, b) => a + b, 0) / nums.length) * 100) / 100,
        unit: data.hourly_units?.[key] ?? "°C",
        hours_with_data: nums.length,
      });
    } else if (key.startsWith("soil_moisture_")) {
      const nums = finiteNums(series);
      if (!nums.length) continue;
      soilMoist.push({
        key,
        depth: key.replace("soil_moisture_", "").replaceAll("_to_", "–"),
        latest: Math.round(nums[nums.length - 1] * 1000) / 1000,
        mean: Math.round((nums.reduce((a, b) => a + b, 0) / nums.length) * 1000) / 1000,
        unit: data.hourly_units?.[key] ?? "m³/m³",
        hours_with_data: nums.length,
      });
    }
  }

  return {
    data_type: data.data_type,
    rainfall: {
      total_mm: rain.length ? Math.round(rain.reduce((a, b) => a + b, 0) * 10) / 10 : null,
      rainy_days: rain.length ? rain.filter((v) => v >= 1.0).length : null,
      max_daily_mm: rain.length ? Math.round(Math.max(...rain) * 10) / 10 : null,
      rainy_day_threshold_mm: 1.0,
      unit: data.daily_units?.precipitation_sum ?? "mm",
      days_with_data: rain.length,
    },
    temperature_stress: {
      high_temp_days: tmax.length ? tmax.filter((v) => v >= 35.0).length : null,
      low_temp_days: tmin.length ? tmin.filter((v) => v <= 5.0).length : null,
      max_c: tmax.length ? Math.round(Math.max(...tmax) * 10) / 10 : null,
      min_c: tmin.length ? Math.round(Math.min(...tmin) * 10) / 10 : null,
      high_threshold_c: 35.0,
      low_threshold_c: 5.0,
      unit: data.daily_units?.temperature_2m_max ?? data.daily_units?.temperature_2m_min ?? "°C",
      days_with_data: Math.max(tmax.length, tmin.length),
    },
    et0: {
      total_mm: et0.length ? Math.round(et0.reduce((a, b) => a + b, 0) * 100) / 100 : null,
      avg_daily_mm: et0.length ? Math.round((et0.reduce((a, b) => a + b, 0) / et0.length) * 100) / 100 : null,
      unit: data.daily_units?.et0_fao_evapotranspiration ?? "mm",
      days_with_data: et0.length,
    },
    sunshine: {
      total_hours: sunHours.length ? Math.round(sunHours.reduce((a, b) => a + b, 0) * 10) / 10 : null,
      avg_daily_hours: sunHours.length ? Math.round((sunHours.reduce((a, b) => a + b, 0) / sunHours.length) * 10) / 10 : null,
      unit: "h",
      days_with_data: sunHours.length,
    },
    vpd: {
      mean_kpa: vpd.length ? Math.round((vpd.reduce((a, b) => a + b, 0) / vpd.length) * 100) / 100 : null,
      max_kpa: vpd.length ? Math.round(Math.max(...vpd) * 100) / 100 : null,
      unit: data.hourly_units?.vapour_pressure_deficit ?? "kPa",
      hours_with_data: vpd.length,
    },
    soil: {
      temperature: soilTemp,
      moisture: soilMoist,
      note: "Model-grid soil estimates, not direct farm soil measurements. Depths are kept separate.",
    },
  };
}

export async function fetchWeatherCatalogue(signal?: AbortSignal): Promise<WeatherCatalogue> {
  const response = await fetch("/api/v1/weather/catalogue", { signal });
  if (!response.ok) throw new Error("unavailable");
  return (await response.json()) as WeatherCatalogue;
}

export async function fetchDistrictFallback(
  state: string,
  district: string,
  signal?: AbortSignal,
): Promise<DistrictFallbackResponse> {
  const params = new URLSearchParams({ state, district });
  const response = await fetch(`/api/v1/weather/district-fallback?${params}`, { signal });
  if (!response.ok) throw new Error("unavailable");
  return (await response.json()) as DistrictFallbackResponse;
}

export async function findWeatherLocations(state: string, district: string, name: string, signal: AbortSignal): Promise<WeatherLocation[]> {
  const params = new URLSearchParams({ state, district, name });
  const response = await fetch(`/api/v1/weather/locations?${params}`, { signal });
  if (!response.ok) throw new Error(response.status === 429 ? "rate" : "unavailable");
  return (await response.json()) as WeatherLocation[];
}

export async function reverseWeatherLocation(latitude: number, longitude: number): Promise<{ state: string | null; district: string | null; place: string | null }> {
  const params = new URLSearchParams({ latitude: String(latitude), longitude: String(longitude) });
  const response = await fetch(`/api/v1/weather/reverse-location?${params}`);
  if (!response.ok) throw new Error("reverse-location-unavailable");
  return (await response.json()) as { state: string | null; district: string | null; place: string | null };
}

export async function fetchWeather(
  location: WeatherLocation,
  mode: WeatherMode,
  day: string,
  signal: AbortSignal,
  endDate = day,
  forecastDays: ForecastDays = DEFAULT_FORECAST_DAYS,
): Promise<WeatherData> {
  const params = new URLSearchParams({
    latitude: String(location.latitude),
    longitude: String(location.longitude),
    mode,
  });
  if (mode === "forecast") {
    params.set("forecast_days", String(forecastDays));
  } else {
    params.set("start_date", day);
    params.set("end_date", endDate);
  }
  const response = await fetch(`/api/v1/weather?${params}`, { signal });
  if (!response.ok) throw new Error(response.status === 429 ? "rate" : "unavailable");
  return (await response.json()) as WeatherData;
}
