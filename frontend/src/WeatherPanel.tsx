import { useEffect, useMemo, useRef, useState } from "react";
import {
  ALLOWED_FORECAST_DAYS,
  computeAgriculturalSummaryClient,
  DEFAULT_FORECAST_DAYS,
  degreesToCompass,
  fetchDistrictFallback,
  fetchWeather,
  fetchWeatherCatalogue,
  findWeatherLocations,
  getLocalDateIso,
  secondsToHours,
  validateHistoricalDateRange,
  type DistrictFallbackResponse,
  type ForecastDays,
  type WeatherCatalogue,
  type WeatherData,
  type WeatherLocation,
  type WeatherMode,
  type WeatherValue,
} from "./weather";
import { blockNegativeKey, commitNonNegativeInput } from "./inputValidation";
import "./weather.css";

type Language = "en" | "hi";

export interface SavedFarmLocationProp {
  state: string;
  district: string;
  placeName: string;
  confirmedPlace: WeatherLocation | null;
  latitude: number | null;
  longitude: number | null;
}

const labels: Record<Language, Record<string, string>> = {
  en: {
    title: "Weather Insights",
    intro: "Explore current conditions, 3/7/14-day forecasts, historical weather, and agricultural model-grid indicators for your chosen location.",
    locationSection: "Independent weather location",
    locationHint: "Separate from Dashboard & Mandi filters. Changes on the Dashboard will not overwrite this view.",
    useSaved: "Use Saved Farm Location",
    noSaved: "No saved farm location found. Set one on the Dashboard first.",
    usedSaved: "Loaded your saved farm location. Confirm or load weather below.",
    needLocation: "Enter or select a State and District to find weather.",
    state: "State / UT",
    district: "District",
    place: "Village or town (optional)",
    placeHint: "Leave blank to search the district name",
    choose: "Select…",
    find: "Find places",
    select: "Choose a matching place",
    noPlaces: "No matching rural or urban place was found in Open-Meteo for this state and district.",
    fallbackTitle: "District Center Estimate",
    fallbackConfirm: "Confirm & use district center",
    fallbackMissing: "No verified district-center fallback coordinates are available for this district. Enter coordinates manually below.",
    manual: "Enter coordinates manually",
    latitude: "Latitude",
    longitude: "Longitude",
    use: "Use coordinates",
    invalid: "Enter valid latitude (-90 to 90) and longitude (-180 to 180).",
    mode: "Data source",
    forecast: "Forecast",
    historical: "Historical reanalysis",
    archived_forecast: "Archived forecast",
    durationLabel: "Forecast duration",
    daysSuffix: "days",
    start: "Start date",
    end: "End date",
    preset7: "Last 7 days",
    preset14: "Last 14 days",
    preset30: "Last 30 days",
    load: "Load weather",
    loading: "Loading weather…",
    unavailable: "Weather service unavailable. Try again later.",
    rate: "Weather request limit reached. Try again later.",
    current: "Current weather overview",
    dailyForecast: "Daily forecast",
    dailyHistory: "Daily weather trends",
    hourlyStrip: "Hourly outlook (next 24 hours)",
    agriTitle: "Agricultural Weather Insights",
    agriNote: "Computed strictly from returned Open-Meteo model data. These are model-grid estimates, not direct farm or soil-lab measurements.",
    rawData: "Detailed raw weather tables",
    dailyTable: "Daily table (all variables)",
    hourlyTable: "Hourly table (by variable)",
    variable: "Variable",
    time: "Time",
    source: "Source",
    licence: "CC BY 4.0",
    grid: "Model grid values can differ from conditions at an individual farm.",
    forecastNote: "Current conditions and forecasts are model estimates, not direct field observations.",
    historicalNote: "Historical weather is reanalysis data, not direct station observations or a forecast.",
    archiveNote: "Archived forecasts are model forecasts saved from earlier dates, not observations or a single run.",
    missing: "Unavailable",
    temperature: "Temperature",
    feelsLike: "Feels like",
    rainInstant: "Current precip.",
    rainToday: "Today's rain total",
    humidity: "Humidity",
    wind: "Wind",
    gusts: "Gusts",
    cloudCover: "Cloud cover",
    pressure: "Pressure (MSL)",
    uvIndex: "UV index",
    condition: "Condition",
    period: "Data coverage",
    retrieved: "Retrieved",
    coordinates: "Coordinates",
    temperatureTrend: "Daily temperature range",
    rainfallTrend: "Daily precipitation",
    noSeries: "No daily series was returned for this period.",
    historicalLimit: "Historical and archived requests support 1 to 31 past days (Asia/Kolkata local date).",
    rangeInvalid: "Choose a valid past date range of 1 to 31 days within provider coverage.",
    rainTotal: "Total rainfall",
    rainyDays: "Rainy days",
    rainyHint: "Days with ≥ 1.0 mm precipitation.",
    tempStress: "Temperature stress days",
    tempStressHigh: "Days ≥ 35°C max",
    tempStressLow: "Days ≤ 5°C min",
    tempStressHint: "General weather-threshold counts only; not a claim of crop-specific damage or yield loss.",
    et0Title: "Reference ET₀",
    et0Hint: "Estimated reference evapotranspiration (atmospheric water demand), not actual field water loss.",
    sunshineTitle: "Sunshine duration",
    sunshineHint: "Converted from seconds to hours (total / avg per day).",
    vpdTitle: "Vapour Pressure Deficit (VPD)",
    vpdHint: "Measures air dryness: higher kPa means air pulls moisture from plants faster.",
    soilTempTitle: "Modelled soil temperature",
    soilMoistTitle: "Modelled soil moisture",
    soilDepthNote: "Exact weather-model layer depths shown separately — not direct farm soil measurements.",
    latestLabel: "Latest",
    meanLabel: "Mean",
    avgDay: "avg/day",
    totalLabel: "total",
    maxLabel: "max",
    minLabel: "min",
    rainProb: "Rain prob",
    districtEstimateBadge: "District Center Estimate",
  },
  hi: {
    title: "मौसम जानकारी",
    intro: "अपने चुने स्थान के लिए वर्तमान मौसम, 3/7/14-दिन का पूर्वानुमान, ऐतिहासिक मौसम और कृषि मॉडल-ग्रिड संकेतक देखें।",
    locationSection: "स्वतंत्र मौसम स्थान",
    locationHint: "डैशबोर्ड और मंडी फ़िल्टर से अलग। डैशबोर्ड पर स्थान बदलने से यह पेज अपने आप नहीं बदलता।",
    useSaved: "सहेजा गया खेत स्थान उपयोग करें",
    noSaved: "कोई सहेजा गया खेत स्थान नहीं मिला। पहले डैशबोर्ड पर सेट करें।",
    usedSaved: "सहेजा गया खेत स्थान भरा गया। नीचे पुष्टि करें या मौसम लोड करें।",
    needLocation: "मौसम खोजने के लिए राज्य और ज़िला चुनें या लिखें।",
    state: "राज्य / केंद्र शासित प्रदेश",
    district: "ज़िला",
    place: "गाँव या कस्बा (वैकल्पिक)",
    placeHint: "ज़िले के नाम से खोजने के लिए खाली छोड़ें",
    choose: "चुनें…",
    find: "स्थान खोजें",
    select: "मिलता स्थान चुनें",
    noPlaces: "इस राज्य और ज़िले में Open-Meteo पर कोई मिलता स्थान नहीं मिला।",
    fallbackTitle: "ज़िला केंद्र अनुमान",
    fallbackConfirm: "पुष्टि करें और ज़िला केंद्र उपयोग करें",
    fallbackMissing: "इस ज़िले के लिए सत्यापित ज़िला-केंद्र निर्देशांक उपलब्ध नहीं हैं। नीचे निर्देशांक स्वयं भरें।",
    manual: "निर्देशांक स्वयं भरें",
    latitude: "अक्षांश",
    longitude: "देशांतर",
    use: "निर्देशांक उपयोग करें",
    invalid: "सही अक्षांश (-90 से 90) और देशांतर (-180 से 180) भरें।",
    mode: "डेटा स्रोत",
    forecast: "पूर्वानुमान",
    historical: "ऐतिहासिक पुनर्विश्लेषण",
    archived_forecast: "संग्रहीत पूर्वानुमान",
    durationLabel: "पूर्वानुमान अवधि",
    daysSuffix: "दिन",
    start: "आरंभ तारीख़",
    end: "अंत तारीख़",
    preset7: "पिछले 7 दिन",
    preset14: "पिछले 14 दिन",
    preset30: "पिछले 30 दिन",
    load: "मौसम देखें",
    loading: "मौसम लोड हो रहा है…",
    unavailable: "मौसम सेवा उपलब्ध नहीं है। बाद में फिर कोशिश करें।",
    rate: "मौसम अनुरोध सीमा पूरी हो गई। बाद में फिर कोशिश करें।",
    current: "वर्तमान मौसम सारांश",
    dailyForecast: "दैनिक पूर्वानुमान",
    dailyHistory: "दैनिक मौसम रुझान",
    hourlyStrip: "प्रति घंटा झलक (अगले 24 घंटे)",
    agriTitle: "कृषि मौसम संकेतक",
    agriNote: "केवल प्राप्त Open-Meteo मॉडल डेटा से गणना। ये मॉडल-ग्रिड अनुमान हैं, खेत या मिट्टी प्रयोगशाला के सीधे माप नहीं।",
    rawData: "विस्तृत कच्ची मौसम तालिकाएँ",
    dailyTable: "दैनिक तालिका (सभी माप)",
    hourlyTable: "प्रति घंटा तालिका",
    variable: "माप",
    time: "समय",
    source: "स्रोत",
    licence: "CC BY 4.0",
    grid: "मॉडल ग्रिड मान किसी खेत की वास्तविक स्थिति से अलग हो सकते हैं।",
    forecastNote: "वर्तमान स्थिति और पूर्वानुमान मॉडल अनुमान हैं, खेत के सीधे माप नहीं।",
    historicalNote: "ऐतिहासिक मौसम पुनर्विश्लेषण है, स्टेशन माप या पूर्वानुमान नहीं।",
    archiveNote: "संग्रहीत पूर्वानुमान पहले की तारीख़ों के मॉडल पूर्वानुमान हैं, अवलोकन नहीं।",
    missing: "उपलब्ध नहीं",
    temperature: "तापमान",
    feelsLike: "महसूस तापमान",
    rainInstant: "वर्तमान वर्षा",
    rainToday: "आज कुल संभावित वर्षा",
    humidity: "आर्द्रता",
    wind: "हवा",
    gusts: "झोंके",
    cloudCover: "बादल आवरण",
    pressure: "वायुदाब (MSL)",
    uvIndex: "यूवी सूचकांक",
    condition: "मौसम स्थिति",
    period: "डेटा कवरेज",
    retrieved: "प्राप्त समय",
    coordinates: "निर्देशांक",
    temperatureTrend: "दैनिक तापमान सीमा",
    rainfallTrend: "दैनिक वर्षण",
    noSeries: "इस अवधि के लिए दैनिक डेटा नहीं मिला।",
    historicalLimit: "ऐतिहासिक और संग्रहीत अनुरोध 1 से 31 पिछले दिनों तक के हैं (स्थानीय IST तारीख़)।",
    rangeInvalid: "स्रोत सीमा के भीतर 1 से 31 दिनों की सही पिछली तारीख़ अवधि चुनें।",
    rainTotal: "कुल वर्षा",
    rainyDays: "बरसाती दिन",
    rainyHint: "≥ 1.0 मिमी वर्षा वाले दिन।",
    tempStress: "तापमान तनाव वाले दिन",
    tempStressHigh: "≥ 35°C अधिकतम वाले दिन",
    tempStressLow: "≤ 5°C न्यूनतम वाले दिन",
    tempStressHint: "केवल सामान्य मौसम सीमा गणना; किसी फसल को नुकसान का दावा नहीं।",
    et0Title: "संदर्भ ET₀",
    et0Hint: "अनुमानित संदर्भ वाष्पोत्सर्जन (वायुमंडलीय पानी की माँग), खेत का वास्तविक पानी नुकसान नहीं।",
    sunshineTitle: "धूप अवधि",
    sunshineHint: "सेकंड से घंटों में परिवर्तित (कुल / दैनिक औसत)।",
    vpdTitle: "वाष्प दबाव कमी (VPD)",
    vpdHint: "हवा का सूखापन: अधिक kPa का अर्थ है हवा पौधों से नमी तेज़ी से खींचती है।",
    soilTempTitle: "मॉडल मिट्टी तापमान",
    soilMoistTitle: "मॉडल मिट्टी नमी",
    soilDepthNote: "मॉडल की अलग-अलग गहराई अलग दिखाई गई है — खेत की मिट्टी जाँच नहीं।",
    latestLabel: "नवीनतम",
    meanLabel: "औसत",
    avgDay: "औसत/दिन",
    totalLabel: "कुल",
    maxLabel: "अधिकतम",
    minLabel: "न्यूनतम",
    rainProb: "वर्षा संभावना",
    districtEstimateBadge: "ज़िला केंद्र अनुमान",
  },
};

const variableNames: Record<string, [string, string]> = {
  temperature_2m: ["Temperature", "तापमान"],
  temperature_2m_max: ["Maximum temperature", "अधिकतम तापमान"],
  temperature_2m_min: ["Minimum temperature", "न्यूनतम तापमान"],
  apparent_temperature: ["Feels like", "महसूस तापमान"],
  apparent_temperature_max: ["Max feels like", "अधिकतम महसूस तापमान"],
  apparent_temperature_min: ["Min feels like", "न्यूनतम महसूस तापमान"],
  dew_point_2m: ["Dew point", "ओस बिंदु"],
  relative_humidity_2m: ["Relative humidity", "सापेक्ष आर्द्रता"],
  precipitation: ["Precipitation", "वर्षण"],
  precipitation_sum: ["Total precipitation", "कुल वर्षण"],
  rain: ["Rain", "बारिश"],
  rain_sum: ["Daily rain", "दैनिक बारिश"],
  showers: ["Showers", "बौछारें"],
  precipitation_probability: ["Rain probability", "वर्षा संभावना"],
  precipitation_probability_max: ["Max rain probability", "अधिकतम वर्षा संभावना"],
  precipitation_probability_mean: ["Avg rain probability", "औसत वर्षा संभावना"],
  precipitation_probability_min: ["Min rain probability", "न्यूनतम वर्षा संभावना"],
  precipitation_hours: ["Precipitation duration", "वर्षण अवधि"],
  vapour_pressure_deficit: ["Vapour pressure deficit (VPD)", "वाष्प दबाव कमी (VPD)"],
  wind_speed_10m: ["Wind speed", "हवा की गति"],
  wind_speed_10m_max: ["Maximum wind speed", "अधिकतम हवा की गति"],
  wind_direction_10m: ["Wind direction", "हवा की दिशा"],
  wind_direction_10m_dominant: ["Dominant wind direction", "प्रमुख हवा दिशा"],
  wind_gusts_10m: ["Wind gusts", "हवा के झोंके"],
  wind_gusts_10m_max: ["Maximum wind gusts", "अधिकतम झोंके"],
  shortwave_radiation: ["Shortwave radiation", "लघुतरंग विकिरण"],
  shortwave_radiation_sum: ["Daily shortwave radiation", "दैनिक लघुतरंग विकिरण"],
  direct_radiation: ["Direct radiation", "प्रत्यक्ष विकिरण"],
  diffuse_radiation: ["Diffuse radiation", "विसरित विकिरण"],
  direct_normal_irradiance: ["Direct normal irradiance (DNI)", "प्रत्यक्ष सामान्य विकिरण (DNI)"],
  sunshine_duration: ["Sunshine duration (hours)", "धूप की अवधि (घंटे)"],
  uv_index: ["UV index", "यूवी सूचकांक"],
  uv_index_max: ["Max UV index", "अधिकतम यूवी सूचकांक"],
  et0_fao_evapotranspiration: ["Reference evapotranspiration (ET₀)", "संदर्भ वाष्पोत्सर्जन (ET₀)"],
  cloud_cover: ["Cloud cover", "बादलों का आवरण"],
  pressure_msl: ["Sea-level pressure", "समुद्र तल वायुदाब"],
  surface_pressure: ["Surface pressure", "सतह वायुदाब"],
  weather_code: ["Weather condition", "मौसम स्थिति"],
};

function variableLabel(key: string, language: Language): string {
  const soil = key.match(/^(soil_temperature|soil_moisture)_(.+)$/);
  if (soil) {
    const label = language === "en"
      ? (soil[1] === "soil_temperature" ? "Soil temperature" : "Soil moisture")
      : (soil[1] === "soil_temperature" ? "मिट्टी का तापमान" : "मिट्टी की नमी");
    return `${label} · ${soil[2].replaceAll("_to_", "–")}`;
  }
  return variableNames[key]?.[language === "en" ? 0 : 1] ?? key.replaceAll("_", " ");
}

function condition(code: WeatherValue | undefined, language: Language): string {
  if (typeof code !== "number") return "—";
  const en = code === 0 ? "Clear" : code <= 3 ? "Cloudy" : code <= 48 ? "Fog" : code <= 57 ? "Drizzle" : code <= 67 ? "Rain" : code <= 77 ? "Snow" : code <= 82 ? "Rain showers" : code <= 86 ? "Snow showers" : "Thunderstorm";
  const hi: Record<string, string> = { Clear: "साफ़", Cloudy: "बादल", Fog: "कोहरा", Drizzle: "बूँदाबाँदी", Rain: "बारिश", Snow: "बर्फ़", "Rain showers": "बौछारें", "Snow showers": "बर्फ़बारी", Thunderstorm: "आँधी-तूफ़ान" };
  return (language === "hi" ? hi[en] : en);
}

function conditionIcon(code: WeatherValue | undefined): string {
  if (typeof code !== "number") return "◌";
  if (code === 0) return "☀";
  if (code <= 3) return "⛅";
  if (code <= 48) return "🌫";
  if (code <= 67 || (code >= 80 && code <= 82)) return "🌧";
  if (code <= 77 || (code >= 85 && code <= 86)) return "❄";
  return "⛈";
}

function fmtNum(value: number | null | undefined, language: Language, maxDigits = 1): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  return new Intl.NumberFormat(language === "hi" ? "hi-IN" : "en-IN", { maximumFractionDigits: maxDigits }).format(value);
}

function formatCell(key: string, value: WeatherValue | undefined, language: Language, unit = ""): string {
  if (value === null || value === undefined) return "—";
  if (key === "weather_code") return `${condition(value, language)} (${value})`;
  if (key === "sunshine_duration") {
    const hrs = secondsToHours(value);
    return hrs === null ? "—" : `${fmtNum(hrs, language, 1)} h`;
  }
  if (key === "wind_direction_10m" || key === "wind_direction_10m_dominant") {
    return degreesToCompass(value, language);
  }
  const formatted = typeof value === "number" ? fmtNum(value, language, 2) : value;
  return `${formatted}${unit ? ` ${unit}` : ""}`;
}

function numberSeries(values: WeatherValue[] | undefined): Array<number | null> {
  return (values ?? []).map((v) => (typeof v === "number" && Number.isFinite(v) ? v : null));
}

function MetricCard({ icon, title, value, note }: { icon: string; title: string; value: string; note?: string }) {
  return (
    <article className="weather-metric-card">
      <span className="weather-metric-icon" aria-hidden="true">{icon}</span>
      <div>
        <small>{title}</small>
        <strong>{value}</strong>
        {note && <span className="weather-metric-note">{note}</span>}
      </div>
    </article>
  );
}

function TemperatureChart({ dates, minimum, maximum, unit, language }: { dates: WeatherValue[]; minimum: Array<number | null>; maximum: Array<number | null>; unit: string; language: Language }) {
  const values = [...minimum, ...maximum].filter((v): v is number => v !== null);
  if (!dates.length || !values.length) return <p className="weather-chart-empty">—</p>;
  const low = Math.min(...values), high = Math.max(...values), range = high - low || 1;
  const x = (index: number, length: number) => 20 + (length <= 1 ? 0 : (index * 360) / (length - 1));
  const y = (value: number) => 120 - ((value - low) / range) * 100;
  const maxPoints = maximum.flatMap((v, i) => (v === null ? [] : [`${x(i, maximum.length)},${y(v)}`]));
  const minPoints = minimum.flatMap((v, i) => (v === null ? [] : [`${x(i, minimum.length)},${y(v)}`]));
  const shownDates = [dates[0], dates[Math.floor((dates.length - 1) / 2)], dates[dates.length - 1]].filter((d, i, arr) => d !== undefined && arr.indexOf(d) === i);
  return (
    <div className="weather-chart-wrap">
      <svg className="weather-chart-svg" viewBox="0 0 400 140" role="img" aria-label={language === "en" ? "Daily minimum and maximum temperature trend" : "दैनिक न्यूनतम और अधिकतम तापमान रुझान"}>
        <line x1="20" y1="120" x2="380" y2="120" className="chart-axis" />
        <line x1="20" y1="70" x2="380" y2="70" className="chart-grid" />
        <line x1="20" y1="20" x2="380" y2="20" className="chart-grid" />
        {maxPoints.length > 0 && <polyline points={maxPoints.join(" ")} className="temperature-max-line" />}
        {minPoints.length > 0 && <polyline points={minPoints.join(" ")} className="temperature-min-line" />}
        <text x="22" y="14" className="chart-unit">{unit}</text>
      </svg>
      <div className="weather-chart-legend">
        <span className="legend-min">{language === "en" ? "Minimum" : "न्यूनतम"}</span>
        <span className="legend-max">{language === "en" ? "Maximum" : "अधिकतम"}</span>
      </div>
      <div className="weather-chart-dates">{shownDates.map((d) => <span key={String(d)}>{String(d).slice(5)}</span>)}</div>
    </div>
  );
}

function RainChart({ dates, values, unit, language }: { dates: WeatherValue[]; values: Array<number | null>; unit: string; language: Language }) {
  const numeric = values.filter((v): v is number => v !== null);
  if (!dates.length || !numeric.length) return <p className="weather-chart-empty">—</p>;
  const peak = Math.max(...numeric, 1);
  const count = Math.min(values.length, 31);
  const barWidth = Math.max(3, Math.min(18, 320 / count - 3));
  const shownDates = [dates[0], dates[Math.floor((dates.length - 1) / 2)], dates[dates.length - 1]].filter((d, i, arr) => d !== undefined && arr.indexOf(d) === i);
  return (
    <div className="weather-chart-wrap">
      <svg className="weather-chart-svg" viewBox="0 0 400 140" role="img" aria-label={language === "en" ? "Daily precipitation trend" : "दैनिक वर्षण रुझान"}>
        <line x1="20" y1="120" x2="380" y2="120" className="chart-axis" />
        <line x1="20" y1="70" x2="380" y2="70" className="chart-grid" />
        <text x="22" y="14" className="chart-unit">{unit}</text>
        {values.slice(0, count).map((v, i) => (v === null ? null : (
          <rect key={`${dates[i]}-${i}`} x={22 + i * (350 / count)} y={120 - (v / peak) * 95} width={barWidth} height={Math.max((v / peak) * 95, 1)} rx="2" className="rain-bar">
            <title>{String(dates[i])}: {v} {unit}</title>
          </rect>
        )))}
      </svg>
      <div className="weather-chart-dates">{shownDates.map((d) => <span key={String(d)}>{String(d).slice(5)}</span>)}</div>
    </div>
  );
}

function WeatherTables({ data, language }: { data: WeatherData; language: Language }) {
  const t = labels[language];
  const hourlyFields = Object.keys(data.hourly).filter((k) => k !== "time");
  const [variable, setVariable] = useState("temperature_2m");
  const selected = hourlyFields.includes(variable) ? variable : hourlyFields[0];
  return (
    <div className="weather-raw-data">
      <details className="weather-details">
        <summary>{t.dailyTable}</summary>
        <div className="weather-scroll">
          <table>
            <thead>
              <tr>
                <th>{t.variable}</th>
                {data.daily.time?.map((day) => <th key={String(day)}>{String(day)}</th>)}
              </tr>
            </thead>
            <tbody>
              {Object.entries(data.daily).filter(([k]) => k !== "time").map(([key, values]) => (
                <tr key={key}>
                  <th>
                    {variableLabel(key, language)}{" "}
                    {key === "sunshine_duration" ? "(h)" : data.daily_units?.[key] ? `(${data.daily_units[key]})` : ""}
                  </th>
                  {values.map((v, i) => <td key={i}>{formatCell(key, v, language)}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </details>

      <details className="weather-details">
        <summary>{t.hourlyTable}</summary>
        {selected && (
          <>
            <label>
              {t.variable}
              <select value={selected} onChange={(e) => setVariable(e.target.value)}>
                {hourlyFields.map((k) => <option key={k} value={k}>{variableLabel(k, language)}</option>)}
              </select>
            </label>
            <div className="weather-scroll weather-hours">
              <table>
                <thead>
                  <tr>
                    <th>{t.time}</th>
                    <th>
                      {variableLabel(selected, language)}{" "}
                      {selected === "sunshine_duration" ? "(h)" : data.hourly_units?.[selected] ?? ""}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.hourly.time?.map((time, i) => (
                    <tr key={String(time)}>
                      <td>{String(time)}</td>
                      <td>{formatCell(selected, data.hourly[selected]?.[i], language)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </details>
    </div>
  );
}

export function WeatherPanel({
  language,
  savedLocation,
}: {
  language: Language;
  savedLocation?: SavedFarmLocationProp;
}) {
  const t = labels[language];
  const [catalogue, setCatalogue] = useState<WeatherCatalogue | null>(null);
  const [state, setState] = useState("");
  const [district, setDistrict] = useState("");
  const [name, setName] = useState("");
  const [places, setPlaces] = useState<WeatherLocation[]>([]);
  const [place, setPlace] = useState<WeatherLocation | null>(null);
  const [fallback, setFallback] = useState<DistrictFallbackResponse | null>(null);
  const [mode, setMode] = useState<WeatherMode>("forecast");
  const [forecastDays, setForecastDays] = useState<ForecastDays>(DEFAULT_FORECAST_DAYS);
  const [startDate, setStartDate] = useState(() => getLocalDateIso(-7));
  const [endDate, setEndDate] = useState(() => getLocalDateIso(-1));
  const [data, setData] = useState<WeatherData | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [infoMessage, setInfoMessage] = useState("");
  const [lat, setLat] = useState("");
  const [lon, setLon] = useState("");
  const weatherRequest = useRef<AbortController | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void fetchWeatherCatalogue(controller.signal)
      .then((cat) => {
        if (!controller.signal.aborted) setCatalogue(cat);
      })
      .catch(() => { /* free-text input remains available if catalogue fails */ });
    return () => {
      controller.abort();
      weatherRequest.current?.abort();
    };
  }, []);

  const selectedStateEntry = useMemo(
    () => catalogue?.states.find((s) => s.state.toLowerCase() === state.trim().toLowerCase()) ?? null,
    [catalogue, state],
  );
  const districtOptions = selectedStateEntry?.districts ?? [];

  function resetWeather() {
    weatherRequest.current?.abort();
    setBusy(false);
    setMessage("");
    setData(null);
  }

  function applyPreset(days: number) {
    resetWeather();
    setStartDate(getLocalDateIso(-days));
    setEndDate(getLocalDateIso(-1));
  }

  function useSavedFarmLocation() {
    if (!savedLocation || (!savedLocation.state.trim() && savedLocation.latitude === null)) {
      setMessage("noSaved");
      setInfoMessage("");
      return;
    }
    resetWeather();
    setFallback(null);
    setPlaces([]);
    setState(savedLocation.state);
    setDistrict(savedLocation.district);
    setName(savedLocation.placeName);
    if (savedLocation.confirmedPlace) {
      setPlace(savedLocation.confirmedPlace);
    } else if (savedLocation.latitude !== null && savedLocation.longitude !== null) {
      setPlace({
        id: "saved-farm",
        name: savedLocation.placeName || savedLocation.district || "Saved farm",
        admin1: savedLocation.state,
        admin2: savedLocation.district,
        admin3: null,
        latitude: savedLocation.latitude,
        longitude: savedLocation.longitude,
      });
    } else {
      setPlace(null);
    }
    setInfoMessage("usedSaved");
  }

  async function searchPlaces() {
    resetWeather();
    setInfoMessage("");
    setPlaces([]);
    setPlace(null);
    setFallback(null);
    if (!state.trim() || !district.trim()) {
      setMessage("needLocation");
      return;
    }
    const controller = new AbortController();
    weatherRequest.current = controller;
    setBusy(true);
    try {
      const results = await findWeatherLocations(state.trim(), district.trim(), name.trim() || district.trim(), controller.signal);
      if (controller.signal.aborted) return;
      if (results.length > 0) {
        setPlaces(results);
      } else {
        setMessage("noPlaces");
        // Check verified district-center fallback (requires explicit farmer confirmation!)
        try {
          const fb = await fetchDistrictFallback(state.trim(), district.trim(), controller.signal);
          if (!controller.signal.aborted) setFallback(fb);
        } catch { /* fallback remains null */ }
      }
    } catch (error) {
      if (!controller.signal.aborted) {
        setMessage(error instanceof Error && error.message === "rate" ? "rate" : "unavailable");
      }
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  function confirmDistrictFallback() {
    if (!fallback?.available || fallback.latitude === undefined || fallback.longitude === undefined) return;
    resetWeather();
    setPlace({
      id: `district-fallback-${fallback.state}-${fallback.district}`,
      name: `${fallback.place_proxy || fallback.district} (${t.districtEstimateBadge})`,
      admin1: fallback.state,
      admin2: fallback.district,
      admin3: null,
      latitude: fallback.latitude,
      longitude: fallback.longitude,
      isDistrictEstimate: true,
      source: fallback.source,
    });
    setMessage("");
  }

  async function loadWeather(overrideDays?: ForecastDays, overrideMode?: WeatherMode) {
    const activeMode = overrideMode ?? mode;
    const activeDays = overrideDays ?? forecastDays;
    if (!place) return;
    if (activeMode !== "forecast" && !validateHistoricalDateRange(startDate, endDate, activeMode)) {
      setMessage("rangeInvalid");
      return;
    }
    resetWeather();
    const controller = new AbortController();
    weatherRequest.current = controller;
    setBusy(true);
    try {
      const result = await fetchWeather(
        place,
        activeMode,
        startDate,
        controller.signal,
        activeMode === "forecast" ? undefined : endDate,
        activeDays,
      );
      if (!controller.signal.aborted) setData(result);
    } catch (error) {
      if (!controller.signal.aborted) {
        setMessage(error instanceof Error && error.message === "rate" ? "rate" : "unavailable");
      }
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  function useCoordinates() {
    resetWeather();
    setFallback(null);
    const latitude = Number(lat), longitude = Number(lon);
    if (!lat.trim() || !lon.trim() || !Number.isFinite(latitude) || !Number.isFinite(longitude) || Math.abs(latitude) > 90 || Math.abs(longitude) > 180) {
      setMessage("invalid");
      return;
    }
    setPlaces([]);
    setPlace({
      id: "manual",
      name: name.trim() || district.trim() || `${latitude.toFixed(3)}, ${longitude.toFixed(3)}`,
      admin1: state.trim() || null,
      admin2: district.trim() || null,
      admin3: null,
      latitude,
      longitude,
    });
  }

  const summary = useMemo(
    () => (data ? data.agricultural_summary ?? computeAgriculturalSummaryClient(data) : null),
    [data],
  );
  const dates = data?.daily.time ?? [];
  const hasDailySeries = dates.length > 0 && ((data?.daily.temperature_2m_max?.length ?? 0) > 0 || (data?.daily.precipitation_sum?.length ?? 0) > 0);
  const latestPastDate = getLocalDateIso(-1);

  return (
    <section className="weather-panel weather-dashboard" aria-labelledby="weather-insights-title">
      <header className="weather-dashboard-hero">
        <div>
          <span className="weather-eyebrow">CROPWISE AI · WEATHER INTELLIGENCE</span>
          <h2 id="weather-insights-title">{t.title}</h2>
          <p>{t.intro}</p>
        </div>
        <div className="weather-hero-mark" aria-hidden="true">☼</div>
      </header>

      {/* 1. Independent Location Selection & Confirmation */}
      <section className="weather-location-card" aria-label={t.locationSection}>
        <div className="weather-location-header-row">
          <div className="weather-location-heading">
            <span className="weather-section-icon" aria-hidden="true">⌖</span>
            <div>
              <h3>{t.locationSection}</h3>
              <p>{t.locationHint}</p>
            </div>
          </div>
          <button type="button" className="weather-ghost-btn" onClick={useSavedFarmLocation}>
            {t.useSaved}
          </button>
        </div>

        <div className="weather-controls">
          <label>
            {t.state}
            <input
              autoComplete="off"
              list="weather-states-list"
              value={state}
              placeholder={t.state}
              onChange={(e) => {
                resetWeather();
                setFallback(null);
                setInfoMessage("");
                setState(e.target.value);
                setDistrict("");
                setName("");
                setPlaces([]);
                setPlace(null);
              }}
            />
            <datalist id="weather-states-list">
              {catalogue?.states.map((s) => <option key={s.iso_code} value={s.state} />)}
            </datalist>
          </label>

          <label>
            {t.district}
            <input
              autoComplete="off"
              list="weather-districts-list"
              value={district}
              placeholder={t.district}
              onChange={(e) => {
                resetWeather();
                setFallback(null);
                setInfoMessage("");
                setDistrict(e.target.value);
                setName("");
                setPlaces([]);
                setPlace(null);
              }}
            />
            <datalist id="weather-districts-list">
              {districtOptions.map((d) => <option key={d.name} value={d.name} />)}
            </datalist>
          </label>

          <label>
            {t.place}
            <input
              autoComplete="off"
              value={name}
              placeholder={t.placeHint}
              onChange={(e) => {
                resetWeather();
                setFallback(null);
                setName(e.target.value);
                setPlaces([]);
                setPlace(null);
              }}
            />
          </label>

          <button type="button" disabled={busy || !state.trim() || !district.trim()} onClick={() => void searchPlaces()}>
            {t.find}
          </button>
        </div>

        {places.length > 0 && (
          <div className="weather-controls">
            <label>
              {t.select}
              <select
                value={place?.id ?? ""}
                onChange={(e) => {
                  resetWeather();
                  setPlace(places.find((item) => String(item.id) === e.target.value) ?? null);
                }}
              >
                <option value="">{t.select}</option>
                {places.map((item) => (
                  <option key={item.id} value={item.id}>
                    {[item.name, item.admin2, item.admin1, `${item.latitude.toFixed(3)}, ${item.longitude.toFixed(3)}`].filter(Boolean).join(" · ")}
                  </option>
                ))}
              </select>
            </label>
          </div>
        )}

        {/* District-center fallback card (explicit confirmation required) */}
        {fallback && (
          fallback.available ? (
            <div className="weather-fallback-card" role="region" aria-label={t.fallbackTitle}>
              <div>
                <span className="weather-estimate-badge">{t.fallbackTitle}</span>
                <strong>{fallback.place_proxy || fallback.district}, {fallback.state}</strong>
                <p>{fallback.latitude?.toFixed(4)}, {fallback.longitude?.toFixed(4)} · {fallback.source}</p>
                <small>{fallback.limitation}</small>
              </div>
              <button type="button" onClick={confirmDistrictFallback}>{t.fallbackConfirm}</button>
            </div>
          ) : (
            <p className="weather-helper-note">{fallback.reason || t.fallbackMissing}</p>
          )
        )}

        <details className="weather-manual">
          <summary>{t.manual}</summary>
          <div className="weather-controls">
            <label>{t.latitude}<input autoComplete="off" type="number" step="any" min="0" value={lat} onKeyDown={blockNegativeKey} onChange={(e) => commitNonNegativeInput(e, setLat)} /></label>
            <label>{t.longitude}<input autoComplete="off" type="number" step="any" min="0" value={lon} onKeyDown={blockNegativeKey} onChange={(e) => commitNonNegativeInput(e, setLon)} /></label>
            <button type="button" onClick={useCoordinates}>{t.use}</button>
          </div>
        </details>

        {place && (
          <div className="weather-selected-place">
            <span aria-hidden="true">●</span>
            <strong>{place.name}</strong>
            <span>{place.latitude.toFixed(4)}, {place.longitude.toFixed(4)}</span>
            {place.isDistrictEstimate && <span className="weather-estimate-badge">{t.districtEstimateBadge}</span>}
          </div>
        )}

        {infoMessage && <p className="weather-info" role="status">{t[infoMessage] ?? infoMessage}</p>}
        {message && <p className="weather-alert" role="alert">{t[message] ?? t.unavailable}</p>}
      </section>

      {/* 2. Mode, Forecast Duration (3 / 7 / 14 days), & Historical Controls */}
      <section className="weather-source-controls">
        <div className="weather-section-heading">
          <div>
            <span className="weather-eyebrow">OPEN-METEO</span>
            <h3>{t.mode}</h3>
          </div>
          {place && <small>{place.name}</small>}
        </div>

        <div className="weather-controls">
          <label>
            {t.mode}
            <select
              value={mode}
              onChange={(e) => {
                const nextMode = e.target.value as WeatherMode;
                resetWeather();
                setMode(nextMode);
              }}
            >
              <option value="forecast">{t.forecast}</option>
              <option value="historical">{t.historical}</option>
              <option value="archived_forecast">{t.archived_forecast}</option>
            </select>
          </label>

          {mode === "forecast" ? (
            <div className="weather-duration-wrap">
              <span className="weather-control-label">{t.durationLabel}</span>
              <div className="weather-pill-group" role="group" aria-label={t.durationLabel}>
                {ALLOWED_FORECAST_DAYS.map((d) => (
                  <button
                    key={d}
                    type="button"
                    className={forecastDays === d ? "weather-pill active" : "weather-pill"}
                    aria-pressed={forecastDays === d}
                    onClick={() => {
                      setForecastDays(d);
                      if (place) void loadWeather(d, "forecast");
                    }}
                  >
                    {d} {t.daysSuffix}
                  </button>
                ))}
              </div>
            </div>
          ) : (
            <>
              <label>
                {t.start}
                <input
                  type="date"
                  value={startDate}
                  min={mode === "historical" ? "1940-01-01" : "2022-01-01"}
                  max={endDate}
                  onChange={(e) => { resetWeather(); setStartDate(e.target.value); }}
                />
              </label>
              <label>
                {t.end}
                <input
                  type="date"
                  value={endDate}
                  min={startDate}
                  max={latestPastDate}
                  onChange={(e) => { resetWeather(); setEndDate(e.target.value); }}
                />
              </label>
            </>
          )}

          <button type="button" disabled={!place || busy} onClick={() => void loadWeather()}>
            {busy ? t.loading : t.load}
          </button>
        </div>

        {mode !== "forecast" && (
          <div className="weather-preset-row">
            <button type="button" className="weather-ghost-btn" onClick={() => applyPreset(7)}>{t.preset7}</button>
            <button type="button" className="weather-ghost-btn" onClick={() => applyPreset(14)}>{t.preset14}</button>
            <button type="button" className="weather-ghost-btn" onClick={() => applyPreset(30)}>{t.preset30}</button>
            <span className="weather-helper-note">{t.historicalLimit}</span>
          </div>
        )}

        {busy && <p className="weather-loading" role="status">{t.loading}</p>}
      </section>

      {/* 3. Results */}
      {data && summary && (
        <section className="weather-standard-result">
          <div className={`weather-provenance-banner ${data.data_type}`}>
            <span className="weather-provenance-dot" />
            <div>
              <strong>
                {data.data_type === "forecast"
                  ? `${t.forecast} · ${data.forecast_days ?? forecastDays} ${t.daysSuffix}`
                  : data.data_type === "reanalysis"
                    ? t.historical
                    : t.archived_forecast}
                {place?.isDistrictEstimate ? ` · ${t.districtEstimateBadge}` : ""}
              </strong>
              <p>
                {data.data_type === "forecast" ? t.forecastNote : data.data_type === "reanalysis" ? t.historicalNote : t.archiveNote}
              </p>
            </div>
          </div>

          {/* Current Weather Overview (strictly separates instantaneous precip vs daily total!) */}
          {data.data_type === "forecast" && data.current && (
            <section className="weather-overview-section">
              <div className="weather-section-heading">
                <h3>{t.current}</h3>
                <small>{String(data.current.time ?? "")} · {data.timezone}</small>
              </div>
              <div className="weather-metric-grid">
                <MetricCard icon="🌡" title={t.temperature} value={formatCell("temperature_2m", data.current.temperature_2m, language, data.current_units?.temperature_2m ?? "°C")} />
                <MetricCard icon="☼" title={t.feelsLike} value={formatCell("apparent_temperature", data.current.apparent_temperature, language, data.current_units?.apparent_temperature ?? "°C")} />
                <MetricCard icon="💧" title={t.humidity} value={formatCell("relative_humidity_2m", data.current.relative_humidity_2m, language, data.current_units?.relative_humidity_2m ?? "%")} />
                <MetricCard icon="🌦" title={t.rainInstant} value={formatCell("precipitation", data.current.precipitation, language, data.current_units?.precipitation ?? "mm")} />
                <MetricCard icon="☂" title={t.rainToday} value={formatCell("precipitation_sum", data.daily.precipitation_sum?.[0], language, data.daily_units?.precipitation_sum ?? "mm")} />
                <MetricCard
                  icon="↗"
                  title={t.wind}
                  value={formatCell("wind_speed_10m", data.current.wind_speed_10m, language, data.current_units?.wind_speed_10m ?? "m/s")}
                  note={`${degreesToCompass(data.current.wind_direction_10m, language)} · ${t.gusts}: ${formatCell("wind_gusts_10m", data.current.wind_gusts_10m, language, data.current_units?.wind_gusts_10m ?? "m/s")}`}
                />
                <MetricCard icon="☁" title={t.cloudCover} value={formatCell("cloud_cover", data.current.cloud_cover, language, data.current_units?.cloud_cover ?? "%")} />
                <MetricCard icon="◌" title={t.pressure} value={formatCell("pressure_msl", data.current.pressure_msl, language, data.current_units?.pressure_msl ?? "hPa")} />
                <MetricCard icon="◈" title={t.uvIndex} value={formatCell("uv_index", data.current.uv_index, language, data.current_units?.uv_index ?? "")} />
                <MetricCard icon={conditionIcon(data.current.weather_code)} title={t.condition} value={condition(data.current.weather_code, language)} />
              </div>
            </section>
          )}

          {/* Daily Forecast Strip + Trend Charts */}
          <section className="weather-overview-section">
            <div className="weather-section-heading">
              <h3>{data.data_type === "forecast" ? `${t.dailyForecast} (${dates.length} ${t.daysSuffix})` : t.dailyHistory}</h3>
              <small>{String(dates[0] ?? "—")} → {String(dates.at(-1) ?? "—")}</small>
            </div>

            {data.data_type === "forecast" && dates.length > 0 && (
              <div className="weather-day-strip" role="list" aria-label={t.dailyForecast}>
                {dates.map((day, idx) => (
                  <article key={String(day)} className="weather-day-card" role="listitem">
                    <small>{String(day).slice(5)}</small>
                    <span className="weather-day-icon" aria-hidden="true">{conditionIcon(data.daily.weather_code?.[idx])}</span>
                    <strong>
                      {fmtNum(typeof data.daily.temperature_2m_min?.[idx] === "number" ? data.daily.temperature_2m_min[idx] as number : null, language, 0)}°
                      {" / "}
                      {fmtNum(typeof data.daily.temperature_2m_max?.[idx] === "number" ? data.daily.temperature_2m_max[idx] as number : null, language, 0)}°
                    </strong>
                    <span>{formatCell("precipitation_sum", data.daily.precipitation_sum?.[idx], language, "mm")}</span>
                    {data.daily.precipitation_probability_max && (
                      <small>{t.rainProb}: {formatCell("precipitation_probability_max", data.daily.precipitation_probability_max[idx], language, "%")}</small>
                    )}
                  </article>
                ))}
              </div>
            )}

            {hasDailySeries ? (
              <div className="weather-trend-grid">
                <article className="weather-chart-card">
                  <header><span aria-hidden="true">⌁</span><div><h4>{t.temperatureTrend}</h4><p>{t.maxLabel} / {t.minLabel}</p></div></header>
                  <TemperatureChart dates={dates} minimum={numberSeries(data.daily.temperature_2m_min)} maximum={numberSeries(data.daily.temperature_2m_max)} unit={data.daily_units.temperature_2m_max ?? "°C"} language={language} />
                </article>
                <article className="weather-chart-card">
                  <header><span aria-hidden="true">☂</span><div><h4>{t.rainfallTrend}</h4><p>{data.daily_units.precipitation_sum ?? "mm"}</p></div></header>
                  <RainChart dates={dates} values={numberSeries(data.daily.precipitation_sum)} unit={data.daily_units.precipitation_sum ?? "mm"} language={language} />
                </article>
              </div>
            ) : <p className="weather-chart-empty">{t.noSeries}</p>}
          </section>

          {/* Hourly Strip (Next 24h) */}
          {data.data_type === "forecast" && (data.hourly.time?.length ?? 0) > 0 && (
            <section className="weather-overview-section">
              <div className="weather-section-heading">
                <h3>{t.hourlyStrip}</h3>
              </div>
              <div className="weather-hourly-strip" role="list">
                {data.hourly.time!.slice(0, 24).map((time, idx) => (
                  <article key={String(time)} className="weather-hour-card" role="listitem">
                    <small>{String(time).slice(11, 16)}</small>
                    <span aria-hidden="true">{conditionIcon(data.hourly.weather_code?.[idx])}</span>
                    <strong>{fmtNum(typeof data.hourly.temperature_2m?.[idx] === "number" ? data.hourly.temperature_2m[idx] as number : null, language, 0)}°</strong>
                    <small>{formatCell("precipitation", data.hourly.precipitation?.[idx], language, "mm")}</small>
                    {data.hourly.precipitation_probability && (
                      <small>{formatCell("precipitation_probability", data.hourly.precipitation_probability[idx], language, "%")}</small>
                    )}
                  </article>
                ))}
              </div>
            </section>
          )}

          {/* Agricultural Weather Insights */}
          <section className="weather-agri-section" aria-labelledby="agri-insights-heading">
            <div className="weather-section-heading">
              <div>
                <span className="weather-eyebrow">MODEL-GRID ESTIMATES</span>
                <h3 id="agri-insights-heading">{t.agriTitle}</h3>
              </div>
            </div>
            <p className="weather-helper-note">{t.agriNote}</p>

            <div className="weather-agri-grid">
              <article className="weather-agri-card">
                <h4>☂ {t.rainTotal}</h4>
                <strong>{summary.rainfall.total_mm !== null ? `${fmtNum(summary.rainfall.total_mm, language, 1)} ${summary.rainfall.unit}` : t.missing}</strong>
                <p>{t.rainyDays}: <b>{summary.rainfall.rainy_days ?? "—"}</b></p>
                <small>{t.rainyHint}</small>
              </article>

              <article className="weather-agri-card">
                <h4>🌡 {t.tempStress}</h4>
                <p>{t.tempStressHigh}: <b>{summary.temperature_stress.high_temp_days ?? "—"}</b></p>
                <p>{t.tempStressLow}: <b>{summary.temperature_stress.low_temp_days ?? "—"}</b></p>
                <small>{t.tempStressHint}</small>
              </article>

              <article className="weather-agri-card">
                <h4>💧 {t.et0Title}</h4>
                <strong>{summary.et0.total_mm !== null ? `${fmtNum(summary.et0.total_mm, language, 1)} ${summary.et0.unit}` : t.missing}</strong>
                <p>{t.avgDay}: <b>{summary.et0.avg_daily_mm !== null ? `${fmtNum(summary.et0.avg_daily_mm, language, 2)} ${summary.et0.unit}` : "—"}</b></p>
                <small>{t.et0Hint}</small>
              </article>

              <article className="weather-agri-card">
                <h4>☀ {t.sunshineTitle}</h4>
                <strong>{summary.sunshine.total_hours !== null ? `${fmtNum(summary.sunshine.total_hours, language, 1)} h` : t.missing}</strong>
                <p>{t.avgDay}: <b>{summary.sunshine.avg_daily_hours !== null ? `${fmtNum(summary.sunshine.avg_daily_hours, language, 1)} h` : "—"}</b></p>
                <small>{t.sunshineHint}</small>
              </article>

              <article className="weather-agri-card">
                <h4>◌ {t.vpdTitle}</h4>
                <strong>{summary.vpd.mean_kpa !== null ? `${fmtNum(summary.vpd.mean_kpa, language, 2)} ${summary.vpd.unit}` : t.missing}</strong>
                <p>{t.maxLabel}: <b>{summary.vpd.max_kpa !== null ? `${fmtNum(summary.vpd.max_kpa, language, 2)} ${summary.vpd.unit}` : "—"}</b></p>
                <small>{t.vpdHint}</small>
              </article>
            </div>

            {(summary.soil.moisture.length > 0 || summary.soil.temperature.length > 0) && (
              <div className="weather-soil-block">
                <p className="weather-helper-note">{t.soilDepthNote}</p>
                <div className="weather-soil-grid">
                  {summary.soil.moisture.length > 0 && (
                    <div className="weather-soil-panel">
                      <h4>{t.soilMoistTitle}</h4>
                      <ul>
                        {summary.soil.moisture.map((m) => (
                          <li key={m.key}>
                            <span>{m.depth}</span>
                            <strong>{fmtNum(m.latest, language, 3)} {m.unit}</strong>
                            <small>{t.meanLabel}: {fmtNum(m.mean, language, 3)}</small>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {summary.soil.temperature.length > 0 && (
                    <div className="weather-soil-panel">
                      <h4>{t.soilTempTitle}</h4>
                      <ul>
                        {summary.soil.temperature.map((m) => (
                          <li key={m.key}>
                            <span>{m.depth}</span>
                            <strong>{fmtNum(m.latest, language, 1)} {m.unit}</strong>
                            <small>{t.meanLabel}: {fmtNum(m.mean, language, 1)}</small>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                </div>
              </div>
            )}
          </section>

          {/* Raw tables collapsed by default */}
          <WeatherTables data={data} language={language} />

          <footer className="weather-source-footer">
            <span>
              {t.source}: <a href="https://open-meteo.com/" target="_blank" rel="noreferrer">Open-Meteo</a> ·{" "}
              <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noreferrer">{t.licence}</a>
            </span>
            <span>{t.period}: {String(data.daily.time?.[0] ?? "—")} → {String(data.daily.time?.at(-1) ?? "—")}</span>
            <span>{data.timezone} · {t.coordinates}: {data.latitude}, {data.longitude}</span>
            <span>{t.retrieved}: {data.retrieved_at_utc}</span>
            <span>{t.grid}</span>
          </footer>
        </section>
      )}
    </section>
  );
}
