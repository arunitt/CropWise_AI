import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { buildPriceParams, estimateYieldValue, fetchStoredPrices, StoredPriceError, type MarketPrice, type PriceResults, type YieldUnit } from "./marketPrices";
import { SuggestionInput } from "./SuggestionInput";
import { WeatherPanel } from "./WeatherPanel";
import { CropRecommendationView } from "./CropRecommendationView";
import { CropEvaluationView } from "./CropEvaluationView";
import { fetchMLCatalogue, MLApiError, type EvaluatePrefill, type FarmMLDraft, type MLCatalogue } from "./mlApi";
import { AboutCropWise } from "./AboutCropWise";
import { DashboardWeatherCard } from "./DashboardWeatherCard";
import { reverseWeatherLocation, type WeatherLocation } from "./weather";
import { ProfitReturnPanel } from "./ProfitReturnPanel";
import { MarketIntelligencePanel } from "./MarketIntelligencePanel";

type Language = "en" | "hi";
type Resource = "history" | "current";
type DashboardView = "dashboard" | "recommend" | "evaluate" | "weather" | "mandi" | "market-intel" | "profit" | "about";
type DashboardLocation = { state: string; district: string; placeName: string; confirmedPlace: WeatherLocation | null; latitude: number | null; longitude: number | null; source: "manual" | "gps" };
const DASHBOARD_LOCATION_KEY = "cropwise.dashboardLocation.v1";
const emptyDashboardLocation: DashboardLocation = { state: "", district: "", placeName: "", confirmedPlace: null, latitude: null, longitude: null, source: "manual" };

function readDashboardLocation(): DashboardLocation {
  try {
    const value = JSON.parse(localStorage.getItem(DASHBOARD_LOCATION_KEY) ?? "null") as Partial<DashboardLocation> | null;
    if (!value || typeof value.state !== "string" || typeof value.district !== "string") return emptyDashboardLocation;
    const candidate = value.confirmedPlace;
    const confirmedPlace = candidate && typeof candidate.name === "string" && Number.isFinite(candidate.latitude) && Number.isFinite(candidate.longitude)
      ? candidate as WeatherLocation : null;
    return { ...emptyDashboardLocation, state: value.state, district: value.district, placeName: typeof value.placeName === "string" ? value.placeName : "", confirmedPlace,
      latitude: typeof value.latitude === "number" ? value.latitude : confirmedPlace?.latitude ?? null,
      longitude: typeof value.longitude === "number" ? value.longitude : confirmedPlace?.longitude ?? null,
      source: value.source === "gps" ? "gps" : "manual" };
  } catch { return emptyDashboardLocation; }
}

// Keep the live integration available for later restoration.
const USE_LIVE_AGMARKNET = false;

interface MarketPriceResponse {
  source: string;
  resource: Resource;
  fetched_at_utc: string;
  filters: Record<string, string>;
  result_count: number;
  total_available: number | null;
  records: MarketPrice[];
}

const copy = {
  en: {
    subtitle: "Market prices for your next farm decision",
    section: "MARKET INTELLIGENCE",
    title: "Mandi prices",
    description: "Check reported crop prices across markets.",
    historical: "Price history",
    current: "Daily feed",
    state: "State",
    allStates: "All states",
    recognized: "Recognized value",
    suggested: "Suggestions available",
    showOptions: "Show options",
    notFound: "No match found. You can still search.",
    unavailable: "Suggestions are unavailable. You can still search.",
    district: "District",
    marketFilter: "Mandi",
    marketPlaceholder: "Any mandi",
    insightsTitle: "Mandi Insights",
    arrivalsUnavailable: "Arrival quantities are not included in the stored records.",
    trendUnavailable: "Historical trend unavailable: stored records contain only one arrival date.",
    latestArrival: "Latest recorded arrival date",
    dataSource: "Data source",
    reviewFlag: "Conflicting price records are flagged for review.",
    districtPlaceholder: "All districts",
    crop: "Crop",
    cropPlaceholder: "e.g. Wheat, Bajra",
    search: "Show prices",
    searching: "Loading…",
    resultOne: "market record",
    resultMany: "market records",
    date: "Arrival date",
    market: "Market",
    cropColumn: "Crop / variety",
    min: "Minimum",
    modal: "Modal",
    max: "Maximum",
    emptyTitle: "No matching records",
    emptyText: "Try another crop or district, or check again later.",
    errorTitle: "Prices could not be loaded",
    providerError: "AGMARKNET is not responding or returned an error. Try again later.",
    serviceError: "The local service could not be reached. Check that the backend is running, then try again.",
    databaseError: "Stored prices could not be loaded. Check the local database and try again.",
    source: "Source: AGMARKNET via data.gov.in",
    storedSource: "Source: local SQLite · AGMARKNET",
    stored: "Stored prices",
    storedInfo: "Prices come from the local database. Check the arrival date shown with each quote.",
    pageOf: "shown on this page",
    fetched: "Retrieved",
    quintal: "₹ / quintal",
    yieldAmount: "Your harvest quantity",
    yieldHint: "Uses min, modal (average) and max ₹/quintal from the records currently shown. This is not a guaranteed sale price.",
    yieldValue: "Estimated value of this harvest",
    yieldMin: "Lowest listed",
    yieldAvg: "Average modal",
    yieldMax: "Highest listed",
    yieldUnitQ: "Quintal",
    yieldUnitKg: "kg",
    yieldUnitT: "Tonne",
    latestInfo: "The arrival date is shown for each quote. A daily feed can include reports from earlier dates.",
    historyInfo: "Historical reports can be revised or arrive late. Check the arrival date shown with each quote.",
  },
  hi: {
    subtitle: "खेती के अगले फैसले के लिए मंडी भाव",
    section: "बाज़ार जानकारी",
    title: "मंडी भाव",
    description: "मंडियों में दर्ज फसल के भाव देखें।",
    historical: "पुराने भाव",
    current: "दैनिक फ़ीड",
    state: "राज्य",
    allStates: "सभी राज्य",
    recognized: "मान पहचाना गया",
    suggested: "सुझाव उपलब्ध हैं",
    showOptions: "विकल्प दिखाएँ",
    notFound: "कोई मिलान नहीं मिला। आप फिर भी खोज सकते हैं।",
    unavailable: "सुझाव उपलब्ध नहीं हैं। आप फिर भी खोज सकते हैं।",
    district: "ज़िला",
    marketFilter: "मंडी",
    marketPlaceholder: "कोई भी मंडी",
    insightsTitle: "मंडी जानकारी",
    arrivalsUnavailable: "सहेजे गए रिकॉर्ड में आवक की मात्रा उपलब्ध नहीं है।",
    trendUnavailable: "पुराना रुझान उपलब्ध नहीं: रिकॉर्ड में केवल एक आवक तारीख़ है।",
    latestArrival: "नवीनतम दर्ज आवक तारीख़",
    dataSource: "डेटा स्रोत",
    reviewFlag: "अलग-अलग भाव वाले रिकॉर्ड समीक्षा के लिए चिह्नित हैं।",
    districtPlaceholder: "सभी ज़िले",
    crop: "फसल",
    cropPlaceholder: "जैसे गेहूँ, बाजरा",
    search: "भाव देखें",
    searching: "लोड हो रहा है…",
    resultOne: "मंडी रिकॉर्ड",
    resultMany: "मंडी रिकॉर्ड",
    date: "आवक की तारीख़",
    market: "मंडी",
    cropColumn: "फसल / किस्म",
    min: "न्यूनतम",
    modal: "मोडल",
    max: "अधिकतम",
    emptyTitle: "कोई रिकॉर्ड नहीं मिला",
    emptyText: "दूसरी फसल या ज़िला चुनें, या बाद में फिर देखें।",
    errorTitle: "भाव लोड नहीं हो सके",
    providerError: "AGMARKNET जवाब नहीं दे रहा है या त्रुटि लौटा रहा है। बाद में फिर कोशिश करें।",
    serviceError: "स्थानीय सेवा उपलब्ध नहीं है। बैकएंड चालू है या नहीं देखें, फिर कोशिश करें।",
    databaseError: "सहेजे गए भाव लोड नहीं हो सके। स्थानीय डेटाबेस जाँचें और फिर कोशिश करें।",
    source: "स्रोत: data.gov.in के ज़रिए AGMARKNET",
    storedSource: "स्रोत: स्थानीय SQLite · AGMARKNET",
    stored: "सहेजे गए भाव",
    storedInfo: "भाव स्थानीय डेटाबेस से हैं। हर भाव के साथ दी गई आवक की तारीख़ देखें।",
    pageOf: "इस पन्ने पर दिखाए गए",
    fetched: "प्राप्त समय",
    quintal: "₹ / क्विंटल",
    yieldAmount: "आपकी उपज की मात्रा",
    yieldHint: "नीचे दिख रहे रिकॉर्ड के न्यूनतम, औसत मोडल और अधिकतम ₹/क्विंटल से गणना है। यह बिक्री की गारंटी नहीं है।",
    yieldValue: "इस उपज का अनुमानित मूल्य",
    yieldMin: "सबसे कम दर्ज",
    yieldAvg: "औसत मोडल",
    yieldMax: "सबसे अधिक दर्ज",
    yieldUnitQ: "क्विंटल",
    yieldUnitKg: "किग्रा",
    yieldUnitT: "टन",
    latestInfo: "हर भाव के साथ आवक की तारीख़ दी गई है। दैनिक फ़ीड में पुरानी तारीख़ की रिपोर्ट भी हो सकती है।",
    historyInfo: "पुराने रिकॉर्ड देर से आ सकते हैं या संशोधित हो सकते हैं। हर भाव के साथ दी गई तारीख़ देखें।",
  },
} satisfies Record<Language, Record<string, string>>;

function formatPrice(value: string | number | null, language: Language): string {
  if (value === null || value === "") return "—";
  const amount = Number(value);
  if (!Number.isFinite(amount)) return "—";
  return new Intl.NumberFormat(language === "hi" ? "hi-IN" : "en-IN", {
    maximumFractionDigits: 2,
  }).format(amount);
}

function displayCrop(record: MarketPrice): string {
  const detail = [record.variety, record.grade].filter(Boolean).join(" · ");
  return detail ? `${record.commodity ?? "—"} · ${detail}` : record.commodity ?? "—";
}

const MAX_AUTO_APPLY_ACCURACY_M = 25_000;

function formatAccuracy(accuracy: number): string {
  if (!Number.isFinite(accuracy) || accuracy <= 0) return "";
  if (accuracy >= 1000) return ` (±${Math.round(accuracy / 1000)} km)`;
  return ` (±${Math.round(accuracy)} m)`;
}

function requestBrowserPosition(options: PositionOptions): Promise<GeolocationPosition> {
  return new Promise((resolve, reject) => {
    if (!navigator.geolocation) {
      reject(Object.assign(new Error("geolocation-unavailable"), { code: 2 }));
      return;
    }
    navigator.geolocation.getCurrentPosition(resolve, reject, options);
  });
}

function locationErrorMessage(error: { code?: number } | null, language: Language): string {
  const code = error && typeof error.code === "number" ? error.code : 0;
  if (language === "hi") {
    if (code === 1) return "स्थान अनुमति नहीं मिली। ब्राउज़र में अनुमति दें, या राज्य और ज़िला हाथ से भरें।";
    if (code === 3) return "स्थान पता करने में समय लग गया। वाई-फ़ाई चालू करके फिर कोशिश करें, या राज्य और ज़िला भरें।";
    return "वर्तमान स्थान उपलब्ध नहीं है। राज्य और ज़िला हाथ से भरें।";
  }
  if (code === 1) return "Location permission was denied. Allow location in the browser, or enter State and District manually.";
  if (code === 3) return "Finding your location timed out. Try again with Wi-Fi on, or enter State and District manually.";
  return "Current location is unavailable in this browser. Enter State and District manually.";
}

function App() {
  const [language, setLanguage] = useState<Language>("en");
  const [view, setView] = useState<DashboardView>("dashboard");
  const [resource, setResource] = useState<Resource>("history");
  const [dashboardLocation, setDashboardLocation] = useState<DashboardLocation>(readDashboardLocation);
  const [defaultRevision, setDefaultRevision] = useState(0);
  const [mlCatalogue, setMlCatalogue] = useState<MLCatalogue | null>(null);
  const [mlCatalogueError, setMlCatalogueError] = useState("");
  const [evaluatePrefill, setEvaluatePrefill] = useState<EvaluatePrefill | null>(null);
  const [locationDraft, setLocationDraft] = useState<DashboardLocation>(dashboardLocation);
  const [locationMessage, setLocationMessage] = useState("");
  const [locating, setLocating] = useState(false);
  const [stateInput, setStateInput] = useState(dashboardLocation.state);
  const [districtInput, setDistrictInput] = useState(dashboardLocation.district);
  const [commodityInput, setCommodityInput] = useState("");
  const [marketInput, setMarketInput] = useState("");
  const [yieldAmount, setYieldAmount] = useState("");
  const [yieldUnit, setYieldUnit] = useState<YieldUnit>("quintals");
  const [data, setData] = useState<PriceResults | null>(null);
  const [errorKind, setErrorKind] = useState<"provider" | "service" | "database" | null>(null);
  const [loading, setLoading] = useState(true);
  const priceRequestId = useRef(0);
  const locationRequestId = useRef(0);
  const locationDraftRef = useRef(locationDraft);
  locationDraftRef.current = locationDraft;
  const t = copy[language];
  

  useEffect(() => {
    try { localStorage.setItem(DASHBOARD_LOCATION_KEY, JSON.stringify(dashboardLocation)); } catch { /* Storage may be disabled in guest browsers. */ }
  }, [dashboardLocation]);

  const applyDashboardLocation = useCallback((next: DashboardLocation, message: string) => {
    setLocationDraft(next);
    setDashboardLocation(next);
    setStateInput(next.state);
    setDistrictInput(next.district);
    setDefaultRevision((revision) => revision + 1);
    setLocationMessage(message);
  }, []);

  const saveDashboardLocation = () => {
    if (!locationDraft.state.trim() || !locationDraft.district.trim()) { setLocationMessage(language === "en" ? "Enter a State and District before saving." : "सहेजने से पहले राज्य और ज़िला भरें।"); return; }
    applyDashboardLocation(locationDraft, language === "en" ? `Saved ${locationDraft.source === "gps" ? "GPS-assisted" : "manual"} farm location.` : "खेत का स्थान सहेजा गया।");
  };

  async function detectCurrentLocation() {
    const requestId = ++locationRequestId.current;
    setLocating(true);
    setLocationMessage(language === "en" ? "Getting your coordinates…" : "आपके निर्देशांक प्राप्त किए जा रहे हैं…");
    if (!navigator.geolocation) {
      setLocating(false);
      setLocationMessage(locationErrorMessage({ code: 2 }, language));
      return;
    }
    try {
      let position: GeolocationPosition;
      try {
        position = await requestBrowserPosition({ enableHighAccuracy: true, timeout: 6000, maximumAge: 0 });
      } catch (error) {
        const code = error && typeof error === "object" && "code" in error ? Number(error.code) : 0;
        if (code === 1) throw error;
        position = await requestBrowserPosition({ enableHighAccuracy: false, timeout: 15000, maximumAge: 0 });
      }
      if (requestId !== locationRequestId.current) return;
      const { coords } = position;
      const accuracyText = formatAccuracy(coords.accuracy);
      if (Number.isFinite(coords.accuracy) && coords.accuracy > MAX_AUTO_APPLY_ACCURACY_M) {
        const km = Math.round(coords.accuracy / 1000);
        setLocationMessage(
          language === "en"
            ? `Your browser returned only a rough network/IP location (${coords.latitude.toFixed(4)}, ${coords.longitude.toFixed(4)}, about ±${km} km accurate), so it was NOT saved. Turn on device location/Wi-Fi or enter your State and District manually.`
            : `ब्राउज़र ने केवल अनुमानित नेटवर्क/IP स्थान दिया (${coords.latitude.toFixed(4)}, ${coords.longitude.toFixed(4)}, लगभग ±${km} किमी की सटीकता), इसलिए इसे सहेजा नहीं गया। डिवाइस लोकेशन/वाई-फ़ाई चालू करें या राज्य और ज़िला हाथ से भरें।`,
        );
        return;
      }
      setLocationMessage(language === "en" ? "Coordinates detected. Looking up the readable location…" : "निर्देशांक मिले। पढ़ने योग्य स्थान खोजा जा रहा है…");
      let detected: { state: string | null; district: string | null; place: string | null } = { state: null, district: null, place: null };
      let lookupFailed = false;
      try {
        detected = await reverseWeatherLocation(coords.latitude, coords.longitude);
      } catch {
        lookupFailed = true;
      }
      if (requestId !== locationRequestId.current) return;
      const current = locationDraftRef.current;
      const next: DashboardLocation = {
        state: detected.state?.trim() || (lookupFailed ? current.state : ""),
        district: detected.district?.trim() || (lookupFailed ? current.district : ""),
        placeName: detected.place?.trim() || "",
        latitude: coords.latitude,
        longitude: coords.longitude,
        source: "gps",
        confirmedPlace: null,
      };
      const detectedLabel = [next.placeName, next.district, next.state].filter(Boolean).join(", ");
      if (!lookupFailed && next.state.trim() && next.district.trim()) {
        applyDashboardLocation(
          next,
          language === "en"
            ? `Using GPS location: ${detectedLabel}. GPS ${coords.latitude.toFixed(5)}, ${coords.longitude.toFixed(5)}${accuracyText}. Edit and save if this is not your farm.`
            : `GPS स्थान: ${detectedLabel}। GPS ${coords.latitude.toFixed(5)}, ${coords.longitude.toFixed(5)}${accuracyText}। यदि यह आपका खेत नहीं है तो बदलकर सहेजें।`,
        );
      } else {
        setLocationDraft(next);
        setLocationMessage(
          language === "en"
            ? `Coordinates detected (${coords.latitude.toFixed(4)}, ${coords.longitude.toFixed(4)})${accuracyText}, but ${lookupFailed ? "address lookup failed" : "State or District could not be confirmed"}. Please enter/verify State and District, then save.`
            : `निर्देशांक मिले (${coords.latitude.toFixed(4)}, ${coords.longitude.toFixed(4)})${accuracyText}, लेकिन ${lookupFailed ? "पता खोज विफल रही" : "राज्य या ज़िला की पुष्टि नहीं हुई"}। कृपया राज्य और ज़िला जाँचकर सहेजें।`,
        );
      }
    } catch (error) {
      if (requestId !== locationRequestId.current) return;
      setLocationMessage(locationErrorMessage(error && typeof error === "object" ? error as { code?: number } : null, language));
    } finally {
      if (requestId === locationRequestId.current) setLocating(false);
    }
  }

  const confirmDashboardPlace = useCallback((place: WeatherLocation) => setDashboardLocation((current) => ({ ...current, confirmedPlace: place, latitude: place.latitude, longitude: place.longitude })), []);

  const query = useMemo(
    () => ({ resource, state: stateInput.trim(), district: districtInput.trim(), commodity: commodityInput.trim(), market: marketInput.trim() }),
    [resource, stateInput, districtInput, commodityInput, marketInput],
  );

  async function loadPrices(event?: FormEvent<HTMLFormElement>, selectedResource = query.resource) {
    event?.preventDefault();
    const requestId = ++priceRequestId.current;
    setLoading(true);
    setErrorKind(null);

    const params = buildPriceParams(query.state, query.district, query.commodity, query.market);
    if (USE_LIVE_AGMARKNET) params.set("resource", selectedResource);

    let failureKind: "provider" | "service" = "service";
    try {
      if (USE_LIVE_AGMARKNET) {
        const response = await fetch(`/api/v1/market-prices?${params.toString()}`);
        if (!response.ok) {
          failureKind = response.status >= 500 ? "provider" : "service";
          throw new Error("Market endpoint returned an error");
        }
        const result = (await response.json()) as MarketPriceResponse;
        if (requestId !== priceRequestId.current) return;
        setData({
          records: result.records,
          total: result.total_available ?? result.result_count,
          fetchedAt: result.fetched_at_utc,
        });
      } else {
        const result = await fetchStoredPrices(params);
        if (requestId === priceRequestId.current) setData(result);
      }
    } catch (error) {
      if (requestId === priceRequestId.current) {
        setData(null);
        setErrorKind(error instanceof StoredPriceError ? "database" : failureKind);
      }
    } finally {
      if (requestId === priceRequestId.current) setLoading(false);
    }
  }

  useEffect(() => {
    void loadPrices();
    // Load stored prices with the currently initialized filters.
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    void fetchMLCatalogue(controller.signal)
      .then((cat) => {
        if (!controller.signal.aborted) {
          setMlCatalogue(cat);
          setMlCatalogueError("");
        }
      })
      .catch((err) => {
        if (!controller.signal.aborted) {
          setMlCatalogueError(err instanceof MLApiError ? err.message : "Supported crop catalogue could not be loaded.");
        }
      });
    return () => controller.abort();
  }, []);

  const handleEvaluateFromRecommendation = useCallback((cropId: string, draft: FarmMLDraft) => {
    setEvaluatePrefill((prev) => ({ cropId, draft, revision: (prev?.revision ?? 0) + 1 }));
    setView("evaluate");
  }, []);

  useEffect(() => {
    if (defaultRevision > 0) void loadPrices();
  }, [defaultRevision]);

  const records = data?.records ?? [];
  const yieldEstimate = estimateYieldValue(records, Number(yieldAmount.replace(",", ".")), yieldUnit);
  const retrievedAt = data?.fetchedAt
    ? new Intl.DateTimeFormat(language === "hi" ? "hi-IN" : "en-IN", {
        dateStyle: "medium",
        timeStyle: "short",
      }).format(new Date(data.fetchedAt))
    : "";
  const sourceLabel = USE_LIVE_AGMARKNET ? t.source : t.storedSource;
  const suggestionLabels = {
    recognized: t.recognized, suggested: t.suggested, notFound: t.notFound, unavailable: t.unavailable,
    showOptions: t.showOptions,
  };

  const navItems: Array<{ id: DashboardView; icon: string; label: string; sublabel?: string }> = [
    { id: "dashboard", icon: "⌂", label: language === "en" ? "Dashboard" : "डैशबोर्ड" },
    { id: "recommend", icon: "🌱", label: language === "en" ? "Find Suitable Crops" : "उपयुक्त फसलें खोजें" },
    { id: "evaluate", icon: "✓", label: language === "en" ? "Evaluate My Crop" : "मेरी फसल का मूल्यांकन" },
    { id: "weather", icon: "☀", label: language === "en" ? "Weather Insights" : "मौसम जानकारी" },
    { id: "mandi", icon: "₹", label: t.insightsTitle },
    { id: "market-intel", icon: "📈", label: language === "en" ? "Market Intelligence" : "बाजार बुद्धिमत्ता" },
    { id: "profit", icon: "📊", label: language === "en" ? "Cost & Return" : "लागत और लाभ" },
    { id: "about", icon: "ⓘ", label: language === "en" ? "About CropWise AI" : "CropWise AI के बारे में" },
  ];

  return (
    <div className="app-shell dashboard-shell">
      <aside className="dashboard-sidebar">
        <button type="button" className="brand sidebar-brand" onClick={() => setView("dashboard")}><span className="brand-mark">cw</span><span>CropWise <strong>AI</strong></span></button>
        <nav aria-label={language === "en" ? "Main navigation" : "मुख्य नेविगेशन"}>
          {navItems.map((item) => (
            <button key={item.id} type="button" className={view === item.id ? "side-link active" : "side-link"} aria-current={view === item.id ? "page" : undefined} onClick={() => setView(item.id)}>
              <span className="side-link-icon" aria-hidden="true">{item.icon}</span><span className="side-link-label">{item.label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-foot">CropWise AI<br/><small>{language === "en" ? "Your farming companion" : "आपकी खेती का साथी"}</small></div>
      </aside>
      <div className="dashboard-main">
      <header className="topbar">
        <button type="button" className="brand topbar-brand" onClick={() => setView("dashboard")} aria-label="CropWise AI home">
          <span className="brand-mark" aria-hidden="true">cw</span>
          <span>CropWise <strong>AI</strong></span>
        </button>
        <div className="topbar-right">
          <span className="region-label"><span className="region-dot" /> India</span>
          <div className="language-switch" aria-label="Language">
            <button type="button" aria-pressed={language === "en"} onClick={() => setLanguage("en")}>EN</button>
            <span aria-hidden="true">/</span>
            <button type="button" aria-pressed={language === "hi"} onClick={() => setLanguage("hi")}>हिं</button>
          </div>
        </div>
      </header>

      <main id="main" className="main-content">
        {view === "dashboard" && <>
        <section className="dashboard-welcome">
          <div><p className="eyebrow">CROPWISE AGRICULTURAL INTELLIGENCE</p><h1>{language === "en" ? "CropWise AI — Your Farming Companion" : "CropWise AI — आपकी खेती का साथी"}</h1><p>{language === "en" ? "Explore crop suitability, local weather and available agricultural evidence for your farm." : "अपनी खेती के लिए फसल उपयुक्तता, स्थानीय मौसम और उपलब्ध कृषि साक्ष्य देखें।"}</p></div>
          <div className="welcome-art" aria-hidden="true"><span>🌾</span><i>✦</i></div>
        </section>
        <section className="dashboard-actions" aria-label={language === "en" ? "Choose a farm journey" : "खेती का रास्ता चुनें"}>
          <button type="button" className="action-card" onClick={() => setView("recommend")}><span className="action-icon">🌱</span><div><p className="eyebrow">01 • PHASE 2</p><h2>{language === "en" ? "Find Suitable Crops" : "उपयुक्त फसलें खोजें"}</h2><p>{language === "en" ? "Rank supported crops for your location and season by productive-harvest likelihood." : "अपने स्थान और मौसम के लिए समर्थित फसलों को उत्पादक उपज संभावना से क्रमबद्ध करें।"}</p></div><b>{language === "en" ? "Find crops →" : "फसलें खोजें →"}</b></button>
          <button type="button" className="action-card action-card-secondary" onClick={() => setView("evaluate")}><span className="action-icon">✓</span><div><p className="eyebrow">02 • PHASE 2 + 3</p><h2>{language === "en" ? "Evaluate My Crop" : "मेरी फसल का मूल्यांकन"}</h2><p>{language === "en" ? "Get independent harvest-likelihood (Phase 2) and yield estimate (Phase 3) for your chosen crop." : "अपनी चुनी फसल के लिए अलग-अलग संभावना (Phase 2) और उपज अनुमान (Phase 3) देखें।"}</p></div><b>{language === "en" ? "Evaluate crop →" : "मूल्यांकन करें →"}</b></button>
        </section>
        <section className="dashboard-location-card" aria-labelledby="dashboard-location-title">
          <div><p className="eyebrow">{language === "en" ? "YOUR FARM" : "आपकी खेती"}</p><h2 id="dashboard-location-title">{language === "en" ? "Default farm location" : "डिफ़ॉल्ट खेती स्थान"}</h2><p>{language === "en" ? "Set it once to use the same location in your farm assessment and dashboard weather. GPS coordinates are sent to OpenStreetMap for reverse lookup." : "इसे एक बार सेट करें ताकि खेती आकलन और मौसम में वही स्थान उपयोग हो। GPS निर्देशांक स्थान पहचान के लिए OpenStreetMap को भेजे जाते हैं।"}</p><small>© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap contributors</a></small></div>
          <div className="dashboard-location-fields">
            <SuggestionInput field="state" label={language === "en" ? "State" : "राज्य"} placeholder={language === "en" ? "Select or type a state" : "राज्य चुनें या लिखें"} value={locationDraft.state} onChange={(state) => setLocationDraft((current) => ({ ...current, state, district: "", placeName: "", confirmedPlace: null, latitude: null, longitude: null, source: "manual" }))} labels={suggestionLabels} />
            <SuggestionInput field="district" label={language === "en" ? "District" : "जिला"} placeholder={language === "en" ? "Select or type a district" : "जिला चुनें या लिखें"} value={locationDraft.district} state={locationDraft.state} onChange={(district) => setLocationDraft((current) => ({ ...current, district, placeName: "", confirmedPlace: null, latitude: null, longitude: null, source: "manual" }))} labels={suggestionLabels} />
            <label className="field">{language === "en" ? "Village / town (optional)" : "गाँव / कस्बा (वैकल्पिक)"}<input value={locationDraft.placeName} onChange={(event) => setLocationDraft((current) => ({ ...current, placeName: event.target.value, confirmedPlace: null, source: current.latitude === null ? "manual" : current.source }))} /></label>
            <button type="button" className="search-button" disabled={locating} onClick={() => void detectCurrentLocation()}>{locating ? (language === "en" ? "Locating…" : "स्थान खोजा जा रहा है…") : (language === "en" ? "Use my current location" : "मेरा वर्तमान स्थान उपयोग करें")}</button>
            <button type="button" className="search-button" onClick={saveDashboardLocation}>{language === "en" ? "Save default location" : "डिफ़ॉल्ट स्थान सहेजें"}</button>
          </div>
          {locationMessage && <p role="status" className="dashboard-weather-message">{locationMessage}</p>}
        </section>
        <DashboardWeatherCard location={dashboardLocation} onConfirm={confirmDashboardPlace} language={language} />
        </>}

        {view === "recommend" && (
          <div id="find-suitable-crops">
            <CropRecommendationView
              language={language}
              catalogue={mlCatalogue}
              catalogueError={mlCatalogueError}
              defaultState={dashboardLocation.state}
              defaultDistrict={dashboardLocation.district}
              defaultRevision={defaultRevision}
              onEvaluateCrop={handleEvaluateFromRecommendation}
            />
          </div>
        )}
        {view === "evaluate" && (
          <div id="evaluate-my-crop">
            <CropEvaluationView
              language={language}
              catalogue={mlCatalogue}
              catalogueError={mlCatalogueError}
              defaultState={dashboardLocation.state}
              defaultDistrict={dashboardLocation.district}
              defaultRevision={defaultRevision}
              prefill={evaluatePrefill}
            />
          </div>
        )}

        {view === "weather" && <section id="weather-insights"><WeatherPanel language={language} savedLocation={dashboardLocation} /></section>}

        {view === "mandi" && <section id="mandi-insights" className="feature-section mandi-insights-page">
        <header className="weather-dashboard-hero">
          <div>
            <span className="weather-eyebrow">{t.section}</span>
            <h2>{t.insightsTitle}</h2>
            <p>{t.description}</p>
          </div>
          <span className="weather-hero-mark" aria-hidden="true">₹</span>
        </header>

        <section className="mandi-content-card" aria-label={t.title}>
          <div className="panel-heading">
            {USE_LIVE_AGMARKNET ? <div className="tabs" role="tablist" aria-label={t.title}>
              <button
                className={resource === "history" ? "tab active" : "tab"}
                type="button"
                role="tab"
                aria-selected={resource === "history"}
                onClick={() => {
                  setResource("history");
                  void loadPrices(undefined, "history");
                }}
              >{t.historical}</button>
              <button
                className={resource === "current" ? "tab active" : "tab"}
                type="button"
                role="tab"
                aria-selected={resource === "current"}
                onClick={() => {
                  setResource("current");
                  void loadPrices(undefined, "current");
                }}
              >{t.current}</button>
            </div> : <span className="market-panel-tab">{t.stored}</span>}
            {data && !loading && <span className="source-label"><span className="live-dot" />{sourceLabel}</span>}
          </div>

          <div className="weather-location-card mandi-filter-card">
          <div className="weather-location-heading">
            <span className="weather-section-icon" aria-hidden="true">⌕</span>
            <div><h3>{t.title}</h3><p>{t.subtitle}</p></div>
          </div>
          <form className="filter-form weather-controls mandi-filter-form" onSubmit={loadPrices}>
            <SuggestionInput field="state" label={t.state} placeholder={t.allStates}
              value={stateInput} onChange={setStateInput} labels={suggestionLabels} />
            <SuggestionInput field="district" label={t.district} placeholder={t.districtPlaceholder}
              value={districtInput} onChange={setDistrictInput} state={stateInput} labels={suggestionLabels} />
            <SuggestionInput field="commodity" label={t.crop} placeholder={t.cropPlaceholder}
              value={commodityInput} onChange={setCommodityInput} state={stateInput} district={districtInput}
              labels={suggestionLabels} className="crop-field" />
            <label className="field">{t.marketFilter}<input value={marketInput} placeholder={t.marketPlaceholder} onChange={(event) => setMarketInput(event.target.value)} /></label>
            <button className="search-button" type="submit" disabled={loading}>
              <span>{loading ? t.searching : t.search}</span>
              {!loading && <span className="button-arrow" aria-hidden="true">↗</span>}
            </button>
          </form>

          <div className="data-note weather-provenance-banner mandi-data-note">
            <span className="info-icon" aria-hidden="true">i</span>
            <p>{USE_LIVE_AGMARKNET ? (resource === "current" ? t.latestInfo : t.historyInfo) : t.storedInfo}</p>
            <span className="unit-note">{t.quintal}</span>
          </div>
          </div>

          {data && !loading && !errorKind && <div className="mandi-data-summary">
            <span className="mandi-meta-fact"><small>{t.latestArrival}</small><strong>{records[0]?.arrival_date ?? "—"}</strong></span>
            <span className="mandi-meta-fact"><small>{t.dataSource}</small><strong>{records[0]?.source ?? "—"}</strong></span>
            <span className="mandi-meta-note">{t.arrivalsUnavailable}</span>
            <span className="mandi-meta-note">{new Set(records.map((record) => record.arrival_date).filter(Boolean)).size > 1
              ? (language === "en" ? "Multiple recorded dates are available in this result set; review the dated records below." : "इस परिणाम में कई दर्ज तारीख़ें हैं; नीचे तारीख़ वाले रिकॉर्ड देखें।")
              : t.trendUnavailable}</span>
            {records.some((record) => record.needs_review) && <span className="mandi-meta-alert">{t.reviewFlag}</span>}
          </div>}

          {records.length > 0 && !loading && !errorKind && <div className="yield-value-card">
            <div className="yield-value-header">
              <h3>{t.yieldValue}</h3>
              <span className="yield-unit-chip">{t.quintal}</span>
            </div>
            <div className="yield-value-fields">
              <label className="field">{t.yieldAmount}<input type="number" min="0" step="any" inputMode="decimal" value={yieldAmount} onChange={(event) => setYieldAmount(event.target.value)} /></label>
              <label className="field">{t.quintal.replace("₹ / ", "")}<select value={yieldUnit} onChange={(event) => setYieldUnit(event.target.value as YieldUnit)}>
                <option value="quintals">{t.yieldUnitQ}</option>
                <option value="kg">{t.yieldUnitKg}</option>
                <option value="tonnes">{t.yieldUnitT}</option>
              </select></label>
            </div>
            {yieldEstimate && <div className="dashboard-weather-metrics yield-metrics-row" aria-label={t.yieldValue}>
              <article><small>{t.yieldMin}</small><strong>₹ {formatPrice(yieldEstimate.minInr, language)}</strong></article>
              <article className="is-highlight"><small>{t.yieldAvg}</small><strong>₹ {formatPrice(yieldEstimate.avgInr, language)}</strong></article>
              <article><small>{t.yieldMax}</small><strong>₹ {formatPrice(yieldEstimate.maxInr, language)}</strong></article>
            </div>}
            <p className="yield-hint">{t.yieldHint}</p>
          </div>}

          <div className="table-heading">
            <div>
              <h2>{USE_LIVE_AGMARKNET ? (resource === "current" ? t.current : t.historical) : t.stored}</h2>
              {data && !loading && (
                <p>{records.length} {records.length === 1 ? t.resultOne : t.resultMany} · {t.pageOf}</p>
              )}
            </div>
            {retrievedAt && !loading && <p className="retrieved-at">{t.fetched} {retrievedAt}</p>}
          </div>

          {loading ? (
            <div className="state-panel" role="status"><span className="spinner" />{t.searching}</div>
          ) : errorKind ? (
            <div className="state-panel state-error" role="alert">
              <span className="state-symbol" aria-hidden="true">!</span>
              <div><h3>{t.errorTitle}</h3><p>{errorKind === "provider" ? t.providerError : errorKind === "database" ? t.databaseError : t.serviceError}</p></div>
              <button type="button" className="retry-button" onClick={() => void loadPrices()}>{t.search}</button>
            </div>
          ) : records.length === 0 ? (
            <div className="state-panel empty-state">
              <span className="empty-icon" aria-hidden="true">⌕</span>
              <h3>{t.emptyTitle}</h3>
              <p>{t.emptyText}</p>
            </div>
          ) : (
            <div className="table-scroll">
              <table>
                <thead>
                  <tr>
                    <th>{t.date}</th>
                    <th>{t.market}</th>
                    <th>{t.cropColumn}</th>
                    <th className="numeric">{t.min}</th>
                    <th className="numeric modal-heading-cell">{t.modal}</th>
                    <th className="numeric">{t.max}</th>
                  </tr>
                </thead>
                <tbody>
                  {records.map((record, index) => (
                    <tr key={`${record.arrival_date}-${record.market}-${record.commodity}-${index}`}>
                      <td><span className="date-text">{record.arrival_date ?? "—"}</span></td>
                      <td>
                        <span className="market-name">{record.market ?? "—"}</span>
                        <span className="market-district">{record.district ?? "—"}</span>
                      </td>
                      <td><span className="crop-name">{displayCrop(record)}</span></td>
                      <td className="numeric price-muted">{formatPrice(record.min_price_inr_per_quintal, language)}</td>
                      <td className="numeric modal-price">{formatPrice(record.modal_price_inr_per_quintal, language)}</td>
                      <td className="numeric price-muted">{formatPrice(record.max_price_inr_per_quintal, language)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
          </section>
        </section>}

        {view === "market-intel" && <MarketIntelligencePanel language={language} />}

        {view === "profit" && <ProfitReturnPanel language={language} defaultState={dashboardLocation.state} defaultDistrict={dashboardLocation.district} defaultRevision={defaultRevision} />}

        {view === "about" && <AboutCropWise language={language} />}

        <footer className="page-footer">
          <span>{sourceLabel}</span>
          <span>{t.quintal} · {retrievedAt ? `${t.fetched} ${retrievedAt}` : ""}</span>
        </footer>
      </main>
      </div>
    </div>
  );
}

export default App;
