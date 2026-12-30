import { useEffect, useState } from "react";
import { fetchWeather, findWeatherLocations, type WeatherData, type WeatherLocation } from "./weather";

type Language = "en" | "hi";
type DashboardLocation = { state: string; district: string; placeName: string; confirmedPlace: WeatherLocation | null; latitude: number | null; longitude: number | null };

const text = {
  en: { title: "Weather for your farm", setup: "Set a State and District above to see local weather.", loading: "Finding your location and loading weather…", choose: "More than one place matched. Select the correct place.", noMatch: "No weather location matched. Check the spelling and try again.", error: "Weather could not be loaded. Your location is saved; try again later.", place: "Confirmed place", temperature: "Temperature", rain: "Rain today", high: "Today's high", source: "Open-Meteo forecast", retry: "Retry" },
  hi: { title: "आपके खेत का मौसम", setup: "स्थानीय मौसम देखने के लिए ऊपर राज्य और ज़िला चुनें।", loading: "स्थान खोजा और मौसम लोड किया जा रहा है…", choose: "एक से अधिक स्थान मिले। सही स्थान चुनें।", noMatch: "मौसम का स्थान नहीं मिला। नाम जाँचकर फिर कोशिश करें।", error: "मौसम लोड नहीं हो सका। स्थान सहेजा है; बाद में फिर कोशिश करें।", place: "पुष्टि किया स्थान", temperature: "तापमान", rain: "आज वर्षा", high: "आज का अधिकतम", source: "Open-Meteo पूर्वानुमान", retry: "फिर कोशिश करें" },
} satisfies Record<Language, Record<string, string>>;

export function DashboardWeatherCard({ location, onConfirm, language }: { location: DashboardLocation; onConfirm: (place: WeatherLocation) => void; language: Language }) {
  const t = text[language];
  const [places, setPlaces] = useState<WeatherLocation[]>([]);
  const [data, setData] = useState<WeatherData | null>(null);
  const [status, setStatus] = useState<"idle" | "loading" | "error" | "no-match" | "choose">("idle");
  const [retry, setRetry] = useState(0);

  useEffect(() => {
    const hasCoordinates = location.latitude !== null && location.longitude !== null;
    if (!location.state.trim() || !location.district.trim()) {
      if (!hasCoordinates) {
        setPlaces([]); setData(null); setStatus("idle");
        return;
      }
    }
    const controller = new AbortController();
    setData(null); setPlaces([]); setStatus("loading");
    async function load() {
      try {
        if (location.confirmedPlace || hasCoordinates) {
          const place = location.confirmedPlace ?? { id: "gps", name: location.placeName || location.district || "GPS", admin1: location.state, admin2: location.district, admin3: null, latitude: location.latitude!, longitude: location.longitude! };
          const weather = await fetchWeather(place, "forecast", "", controller.signal);
          if (!controller.signal.aborted) { setData(weather); setStatus("idle"); }
          return;
        }
        const matches = await findWeatherLocations(location.state, location.district, location.placeName.trim() || location.district, controller.signal);
        if (controller.signal.aborted) return;
        if (matches.length === 0) { setStatus("no-match"); return; }
        if (matches.length > 1) { setPlaces(matches); setStatus("choose"); return; }
        onConfirm(matches[0]);
      } catch {
        if (!controller.signal.aborted) setStatus("error");
      }
    }
    void load();
    return () => controller.abort();
  }, [location.state, location.district, location.placeName, location.confirmedPlace, location.latitude, location.longitude, onConfirm, retry]);

  const current = data?.current ?? {};
  const value = (key: string, unit: string) => {
    const item = current[key] ?? data?.daily[key]?.[0];
    return typeof item === "number" ? `${item} ${data?.current_units?.[key] ?? data?.daily_units[key] ?? unit}` : "—";
  };

  return <section className="dashboard-weather-card" aria-labelledby="dashboard-weather-title">
    <div className="dashboard-weather-heading"><div><p className="eyebrow">{t.source}</p><h2 id="dashboard-weather-title">{t.title}</h2></div><span aria-hidden="true">☼</span></div>
    {(!location.state.trim() || !location.district.trim()) && location.latitude === null ? <p className="dashboard-weather-message">{t.setup}</p> : status === "loading" ? <p className="dashboard-weather-message" role="status">{t.loading}</p> : status === "choose" ? <div className="dashboard-weather-message"><p>{t.choose}</p><label className="field">{t.place}<select value="" onChange={(event) => { const selected = places.find((place) => String(place.id) === event.target.value); if (selected) onConfirm(selected); }}><option value="">—</option>{places.map((place) => <option key={place.id} value={place.id}>{[place.name, place.admin2, place.admin1, place.latitude, place.longitude].filter(Boolean).join(" · ")}</option>)}</select></label></div> : status === "no-match" || status === "error" ? <div className="dashboard-weather-message" role="alert"><p>{status === "no-match" ? t.noMatch : t.error}</p><button type="button" className="retry-button" onClick={() => { setStatus("loading"); setRetry((value) => value + 1); }}> {t.retry}</button></div> : data ? <>
      <p className="dashboard-weather-place">{location.confirmedPlace?.name ?? (location.placeName || location.district)}, {location.confirmedPlace?.admin1 ?? location.state} · {data.daily.time?.[0] ?? ""}</p>
      <div className="dashboard-weather-metrics"><article><small>{t.temperature}</small><strong>{value("temperature_2m", "°C")}</strong></article><article><small>{t.rain}</small><strong>{value("precipitation_sum", "mm")}</strong></article><article><small>{t.high}</small><strong>{value("temperature_2m_max", "°C")}</strong></article></div>
    </> : null}
  </section>;
}
