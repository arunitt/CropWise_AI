import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  calculateElapsedDays,
  emptyFarmMLDraft,
  fetchCropEvaluation,
  getSupportedCropsFor,
  MLApiError,
  type CropEvaluationResponse,
  type EvaluatePrefill,
  type FarmMLDraft,
  type MLCatalogue,
  type PredictionStage,
  type Season,
} from "./mlApi";
import { blockNegativeKey, commitNonNegativeInput, isPositiveNumberValue } from "./inputValidation";
import "./mlViews.css";

type Language = "en" | "hi";

const EXACT_LIKELIHOOD_EN = "Model-estimated productive-harvest likelihood";
const LIKELIHOOD_HI = "मॉडल द्वारा अनुमानित उत्पादक उपज की संभावना";

const copy = {
  en: {
    badge: "Evaluate Your Crop",
    title: "Evaluate My Crop",
    intro: "Assess a crop you plan to grow or are already growing.",
    step1: "Crop, Location & Stage",
    step1Sub: "Select your location, season, supported crop, and prediction stage.",
    state: "State / UT",
    district: "District",
    season: "Growing season",
    crop: "Supported crop",
    cropSearch: "Check another crop name (optional)",
    cropSearchPlaceholder: "e.g. Apple, Wheat…",
    unsupportedSearch: "Prediction unavailable: this crop is not supported for the selected state and season. No substitute crop is used.",
    choose: "Select…",
    stageLabel: "Prediction stage",
    beforeSowing: "Before Sowing",
    beforeSowingDesc: "No sowing date required. Uses available historical/climate context without realized future weather.",
    duringGrowth: "During Growth",
    duringGrowthDesc: "Sowing date required for yield prediction. Crop progress is calculated automatically from crop duration.",
    sowingDate: "Sowing date",
    elapsedDays: "Elapsed growing days",
    autoProgress: "Calculated progress",
    futureDateErr: "Sowing date cannot be in the future.",
    sowingMissingWarn: "Add your sowing date to receive an estimated yield. Productive-harvest likelihood will still be shown without it.",
    landArea: "Land area (hectares, optional)",
    landAreaHint: "Used only to calculate Estimated Total Production = Yield × Land Area.",
    optionalSoil: "Optional: Soil characteristics & lab values",
    optionalSoilSub: "Leave blank if unknown",
    soilType: "Soil texture",
    soilPh: "Soil pH (0–14)",
    nitrogen: "Nitrogen (N, kg/ha)",
    phosphorus: "Phosphorus (P, kg/ha)",
    potassium: "Potassium (K, kg/ha)",
    organicCarbon: "Organic carbon (%)",
    optionalPractices: "Optional: Water & farming details",
    optionalPracticesSub: "Leave blank if unknown",
    irrAvail: "Irrigation availability",
    irrType: "Irrigation type",
    fertType: "Fertilizer type",
    fertQty: "Fertilizer quantity (kg/ha)",
    manureUsage: "Organic manure used?",
    manureQty: "Manure quantity",
    manureUnit: "Manure unit",
    farmingMethod: "Farming method",
    prevCrop: "Previous crop",
    submit: "Evaluate Crop",
    loading: "Running the independent Crop Success and Yield Prediction models…",
    requiredErr: "Please select State, District, Season, and a supported Crop.",
    phErr: "Soil pH must be between 0 and 14.",
    areaErr: "Land area must be a positive number (in hectares).",
    catalogueErr: "Could not load the supported crop catalogue. Please check that the backend is running.",
    p2Title: "Productive Harvest Assessment",
    p3Title: "Estimated Yield",
    yieldUnit: "tonnes per hectare (t/ha)",
    yieldUnavailable: "Yield Prediction Unavailable",
    totalProdTitle: "Estimated Total Production",
    totalProdCalc: "Calculated value (not an ML prediction): Predicted Yield (t/ha) × Land Area (ha).",
    positiveFactors: "Supporting model factors",
    negativeFactors: "Limiting model factors",
    missingHints: "Optional inputs that may refine this assessment",
    provTitle: "Data provenance summary",
    farmerProvided: "Farmer-provided",
    external: "External",
    derived: "Derived",
    missing: "Missing (optional)",
    none: "None",
    notSure: "Not sure / unknown",
  },
  hi: {
    badge: "अपनी फसल का मूल्यांकन करें",
    title: "मेरी फसल का मूल्यांकन करें",
    intro: "जिस फसल को आप उगाने की योजना बना रहे हैं या पहले से उगा रहे हैं, उसका मूल्यांकन करें।",
    step1: "फसल, स्थान और चरण",
    step1Sub: "राज्य, ज़िला, मौसम, समर्थित फसल और भविष्यवाणी का चरण चुनें।",
    state: "राज्य / केंद्र शासित प्रदेश",
    district: "ज़िला",
    season: "फसल का मौसम",
    crop: "समर्थित फसल",
    cropSearch: "किसी अन्य फसल का नाम जाँचें (वैकल्पिक)",
    cropSearchPlaceholder: "जैसे सेब, गेहूँ…",
    unsupportedSearch: "पूर्वानुमान उपलब्ध नहीं: यह फसल चुने गए राज्य और मौसम के लिए समर्थित नहीं है। कोई दूसरी फसल नहीं बदली जाती।",
    choose: "चुनें…",
    stageLabel: "पूर्वानुमान चरण",
    beforeSowing: "बुवाई से पहले",
    beforeSowingDesc: "बुवाई तिथि आवश्यक नहीं। भविष्य के वास्तविक मौसम का उपयोग नहीं होता।",
    duringGrowth: "फसल वृद्धि के दौरान",
    duringGrowthDesc: "उपज अनुमान के लिए बुवाई तिथि आवश्यक है। फसल की प्रगति अवधि से अपने आप निकलती है।",
    sowingDate: "बुवाई की तारीख़",
    elapsedDays: "बीते हुए दिन",
    autoProgress: "गणना की गई प्रगति",
    futureDateErr: "बुवाई की तारीख़ भविष्य की नहीं हो सकती।",
    sowingMissingWarn: "अनुमानित उपज देखने के लिए अपनी बुवाई की तारीख़ जोड़ें। इसके बिना भी उत्पादक उपज की संभावना दिखाई जाएगी।",
    landArea: "खेत का क्षेत्रफल (हेक्टेयर, वैकल्पिक)",
    landAreaHint: "केवल कुल अनुमानित उत्पादन = उपज × क्षेत्रफल निकालने के लिए।",
    optionalSoil: "वैकल्पिक: मिट्टी की जानकारी और जाँच मान",
    optionalSoilSub: "पता न हो तो खाली छोड़ें",
    soilType: "मिट्टी की बनावट",
    soilPh: "मिट्टी pH (0–14)",
    nitrogen: "नाइट्रोजन (N, किग्रा/हे.)",
    phosphorus: "फॉस्फोरस (P, किग्रा/हे.)",
    potassium: "पोटैशियम (K, किग्रा/हे.)",
    organicCarbon: "जैविक कार्बन (%)",
    optionalPractices: "वैकल्पिक: सिंचाई और खेती के तरीके",
    optionalPracticesSub: "पता न हो तो खाली छोड़ें",
    irrAvail: "सिंचाई उपलब्धता",
    irrType: "सिंचाई प्रकार",
    fertType: "उर्वरक प्रकार",
    fertQty: "उर्वरक मात्रा (किग्रा/हे.)",
    manureUsage: "जैविक खाद का उपयोग?",
    manureQty: "खाद की मात्रा",
    manureUnit: "खाद इकाई",
    farmingMethod: "खेती का तरीका",
    prevCrop: "पिछली फसल",
    submit: "फसल का मूल्यांकन करें",
    loading: "क्रॉप सक्सेस और उपज पूर्वानुमान मॉडल अलग-अलग चल रहे हैं…",
    requiredErr: "कृपया राज्य, ज़िला, मौसम और एक समर्थित फसल चुनें।",
    phErr: "मिट्टी का pH 0 से 14 के बीच होना चाहिए।",
    areaErr: "क्षेत्रफल धनात्मक संख्या (हेक्टेयर में) होना चाहिए।",
    catalogueErr: "समर्थित फसल सूची लोड नहीं हो सकी। कृपया जाँचें कि बैकएंड चालू है।",
    p2Title: "उत्पादक उपज आकलन",
    p3Title: "अनुमानित उपज",
    yieldUnit: "टन प्रति हेक्टेयर (t/ha)",
    yieldUnavailable: "Yield Prediction Unavailable",
    totalProdTitle: "अनुमानित कुल उत्पादन",
    totalProdCalc: "गणना किया गया मान (ML भविष्यवाणी नहीं): अनुमानित उपज (t/ha) × क्षेत्रफल (हेक्टेयर)।",
    positiveFactors: "सहायक मॉडल कारक",
    negativeFactors: "सीमित करने वाले कारक",
    missingHints: "वैकल्पिक जानकारी जो आकलन सुधार सकती है",
    provTitle: "डेटा स्रोत सारांश",
    farmerProvided: "किसान द्वारा दी गई",
    external: "बाहरी",
    derived: "व्युत्पन्न",
    missing: "अनुपलब्ध (वैकल्पिक)",
    none: "कोई नहीं",
    notSure: "पता नहीं",
  },
} satisfies Record<Language, Record<string, string>>;

function prettyFactor(name: string): string {
  return name.replaceAll("_", " ");
}

export function CropEvaluationView({
  language,
  catalogue,
  catalogueError,
  defaultState,
  defaultDistrict,
  defaultRevision,
  prefill,
}: {
  language: Language;
  catalogue: MLCatalogue | null;
  catalogueError: string;
  defaultState: string;
  defaultDistrict: string;
  defaultRevision: number;
  prefill: EvaluatePrefill | null;
}) {
  const t = copy[language];
  const [draft, setDraft] = useState<FarmMLDraft>(() =>
    prefill ? { ...prefill.draft } : emptyFarmMLDraft(defaultState, defaultDistrict),
  );
  const [cropId, setCropId] = useState(prefill?.cropId ?? "");
  const [cropSearch, setCropSearch] = useState("");
  const [stage, setStage] = useState<PredictionStage>("before_sowing");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<CropEvaluationResponse | null>(null);
  const previousDefaultRevision = useRef(defaultRevision);

  useEffect(() => {
    if (!prefill) return;
    setDraft({ ...prefill.draft });
    setCropId(prefill.cropId);
    setCropSearch("");
    setError("");
    setResult(null);
  }, [prefill?.revision]);

  useEffect(() => {
    if (previousDefaultRevision.current === defaultRevision) return;
    previousDefaultRevision.current = defaultRevision;
    setDraft((current) => ({ ...current, state: defaultState, district: defaultDistrict }));
    setError("");
    setResult(null);
  }, [defaultRevision, defaultState, defaultDistrict]);

  const selectedStateObj = useMemo(
    () => catalogue?.states.find((s) => s.state.toLowerCase() === draft.state.toLowerCase()) ?? null,
    [catalogue, draft.state],
  );
  const districts = selectedStateObj?.districts ?? [];
  const supportedCrops = useMemo(
    () => getSupportedCropsFor(catalogue, draft.state, draft.season),
    [catalogue, draft.state, draft.season],
  );
  const selectedCrop = useMemo(
    () => supportedCrops.find((c) => c.crop_id === cropId) ?? null,
    [supportedCrops, cropId],
  );

  // Check if user searched for a crop that is unsupported for this state+season
  const unsupportedQueryMatch = useMemo(() => {
    const q = cropSearch.trim().toLowerCase();
    if (!q || !draft.state || !draft.season) return false;
    return !supportedCrops.some(
      (c) =>
        c.crop_name.toLowerCase().includes(q) ||
        c.name_hi.toLowerCase().includes(q) ||
        c.crop_id.toLowerCase().includes(q),
    );
  }, [cropSearch, supportedCrops, draft.state, draft.season]);

  const todayIso = new Date().toISOString().slice(0, 10);
  const elapsedDays = stage === "during_growth" ? calculateElapsedDays(draft.sowing_date, todayIso) : null;
  const isFutureSowing = elapsedDays !== null && elapsedDays < 0;
  const autoProgressPct =
    elapsedDays !== null && elapsedDays >= 0 && selectedCrop
      ? Math.min(100, Math.round((elapsedDays / Math.max(1, selectedCrop.duration_days_avg)) * 100))
      : null;

  function updateField<K extends keyof FarmMLDraft>(key: K, value: FarmMLDraft[K]) {
    setDraft((curr) => ({ ...curr, [key]: value }));
    setError("");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!draft.state || !draft.district || !draft.season || !cropId) {
      setError(t.requiredErr);
      return;
    }
    if (!selectedCrop) {
      setError(t.unsupportedSearch);
      return;
    }
    if (draft.sowing_date && isFutureSowing) {
      setError(t.futureDateErr);
      return;
    }
    if (draft.soil_ph.trim()) {
      const ph = Number(draft.soil_ph);
      if (!Number.isFinite(ph) || ph < 0 || ph > 14) {
        setError(t.phErr);
        return;
      }
    }
    if (draft.land_area.trim()) {
      const area = Number(draft.land_area);
      if (!Number.isFinite(area) || area <= 0) {
        setError(t.areaErr);
        return;
      }
    }

    setLoading(true);
    setResult(null);
    try {
      const data = await fetchCropEvaluation(cropId, stage, draft);
      setResult(data);
    } catch (err) {
      setError(err instanceof MLApiError ? err.message : t.catalogueErr);
    } finally {
      setLoading(false);
    }
  }

  const seasons: Season[] = catalogue?.seasons ?? ["Kharif", "Rabi", "Zaid", "Perennial"];

  return (
    <section className="ml-journey" aria-labelledby="eval-view-title">
      <header className="ml-hero ml-hero-eval">
        <div>
          <span className="ml-hero-badge">{t.badge}</span>
          <h1 id="eval-view-title">{t.title}</h1>
          <p>{t.intro}</p>
        </div>
        <div className="ml-hero-mark" aria-hidden="true">✓</div>
      </header>

      {catalogueError && <p className="ml-error" role="alert">{catalogueError || t.catalogueErr}</p>}

      <form className="ml-card" onSubmit={(e) => void handleSubmit(e)} autoComplete="off">
        <div className="ml-step-header">
          <span className="ml-step-num">1</span>
          <div>
            <h2>{t.step1}</h2>
            <p>{t.step1Sub}</p>
          </div>
        </div>

        <div className="ml-stage-toggle" role="radiogroup" aria-label={t.stageLabel}>
          <button
            type="button"
            className={`ml-stage-btn ${stage === "before_sowing" ? "active" : ""}`}
            aria-pressed={stage === "before_sowing"}
            onClick={() => { setStage("before_sowing"); setError(""); }}
          >
            <strong>{t.beforeSowing}</strong>
            <small>{t.beforeSowingDesc}</small>
          </button>
          <button
            type="button"
            className={`ml-stage-btn ${stage === "during_growth" ? "active" : ""}`}
            aria-pressed={stage === "during_growth"}
            onClick={() => { setStage("during_growth"); setError(""); }}
          >
            <strong>{t.duringGrowth}</strong>
            <small>{t.duringGrowthDesc}</small>
          </button>
        </div>

        <div className="ml-grid">
          <label className="ml-field">
            <span>{t.state}<span className="ml-req">*</span></span>
            <select
              value={draft.state}
              onChange={(e) => {
                setDraft((c) => ({ ...c, state: e.target.value, district: "" }));
                setCropId("");
                setError("");
              }}
            >
              <option value="">{t.choose}</option>
              {catalogue?.states.map((s) => (
                <option key={s.iso_code} value={s.state}>{s.state}</option>
              ))}
            </select>
          </label>

          <label className="ml-field">
            <span>{t.district}<span className="ml-req">*</span></span>
            <select
              value={draft.district}
              disabled={!draft.state}
              onChange={(e) => updateField("district", e.target.value)}
            >
              <option value="">{t.choose}</option>
              {districts.map((d) => (
                <option key={d.name} value={d.name}>{d.name}</option>
              ))}
            </select>
          </label>

          <label className="ml-field">
            <span>{t.season}<span className="ml-req">*</span></span>
            <select
              value={draft.season}
              onChange={(e) => {
                updateField("season", e.target.value as Season | "");
                setCropId("");
              }}
            >
              <option value="">{t.choose}</option>
              {seasons.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </label>

          <label className="ml-field">
            <span>{t.crop}<span className="ml-req">*</span></span>
            <select
              value={cropId}
              disabled={!draft.state || !draft.season}
              onChange={(e) => { setCropId(e.target.value); setError(""); }}
            >
              <option value="">{t.choose}</option>
              {supportedCrops.map((c) => (
                <option key={c.crop_id} value={c.crop_id}>
                  {language === "hi" ? c.name_hi : c.crop_name} ({c.duration_days_avg}d)
                </option>
              ))}
            </select>
          </label>

          <label className="ml-field">
            {t.cropSearch}
            <input
              value={cropSearch}
              placeholder={t.cropSearchPlaceholder}
              onChange={(e) => setCropSearch(e.target.value)}
            />
          </label>

          <label className="ml-field">
            {t.landArea}
            <input
              type="number"
              step="any"
              min="0"
              placeholder="e.g. 2.5"
              value={draft.land_area}
              onKeyDown={blockNegativeKey}
              onChange={(e) => commitNonNegativeInput(e, (value) => updateField("land_area", value))}
              onBlur={(e) => {
                const value = e.target.value;
                if (value.trim() !== "" && !isPositiveNumberValue(value)) setError(t.areaErr);
              }}
            />
            <small>{t.landAreaHint}</small>
          </label>
        </div>

        {unsupportedQueryMatch && (
          <div className="ml-unsupported-list" role="alert">{t.unsupportedSearch}</div>
        )}

        {stage === "during_growth" && (
          <div style={{ marginTop: 14 }}>
            <div className="ml-grid-2">
              <label className="ml-field">
                <span>{t.sowingDate} <small>({language === "en" ? "needed for estimated yield" : "अनुमानित उपज के लिए आवश्यक"})</small></span>
                <input
                  type="date"
                  max={todayIso}
                  value={draft.sowing_date}
                  onChange={(e) => updateField("sowing_date", e.target.value)}
                />
              </label>
            </div>
            {!draft.sowing_date && (
              <p className="ml-warning" role="status">{t.sowingMissingWarn}</p>
            )}
            {isFutureSowing && (
              <p className="ml-error" role="alert">{t.futureDateErr}</p>
            )}
            {elapsedDays !== null && elapsedDays >= 0 && selectedCrop && (
              <div className="ml-progress-preview">
                <span><strong>{t.elapsedDays}:</strong> {elapsedDays}</span>
                <span><strong>{t.autoProgress}:</strong> {autoProgressPct}% ({selectedCrop.duration_days_avg}d avg)</span>
              </div>
            )}
          </div>
        )}

        <div style={{ display: "grid", gap: 12, marginTop: 18 }}>
          <details className="ml-collapsible">
            <summary>
              {t.optionalSoil}
              <span>{t.optionalSoilSub} ▾</span>
            </summary>
            <div className="ml-collapsible-body ml-grid">
              <label className="ml-field">
                {t.soilType}
                <select value={draft.soil_type} onChange={(e) => updateField("soil_type", e.target.value)}>
                  <option value="">{t.notSure}</option>
                  {["Sandy", "Loamy Sand", "Sandy Loam", "Loam", "Silt Loam", "Clay Loam", "Clay"].map((x) => (
                    <option key={x} value={x}>{x}</option>
                  ))}
                </select>
              </label>
              <label className="ml-field">
                {t.soilPh}
                <input type="number" step="0.1" min="0" max="14" value={draft.soil_ph} placeholder="e.g. 6.8" onKeyDown={blockNegativeKey} onChange={(e) => commitNonNegativeInput(e, (value) => updateField("soil_ph", value))} />
              </label>
              <label className="ml-field">
                {t.nitrogen}
                <input type="number" step="any" min="0" value={draft.nitrogen_kg_ha} placeholder="kg/ha" onKeyDown={blockNegativeKey} onChange={(e) => commitNonNegativeInput(e, (value) => updateField("nitrogen_kg_ha", value))} />
              </label>
              <label className="ml-field">
                {t.phosphorus}
                <input type="number" step="any" min="0" value={draft.phosphorus_kg_ha} placeholder="kg/ha" onKeyDown={blockNegativeKey} onChange={(e) => commitNonNegativeInput(e, (value) => updateField("phosphorus_kg_ha", value))} />
              </label>
              <label className="ml-field">
                {t.potassium}
                <input type="number" step="any" min="0" value={draft.potassium_kg_ha} placeholder="kg/ha" onKeyDown={blockNegativeKey} onChange={(e) => commitNonNegativeInput(e, (value) => updateField("potassium_kg_ha", value))} />
              </label>
              <label className="ml-field">
                {t.organicCarbon}
                <input type="number" step="0.01" min="0" max="20" value={draft.organic_carbon_pct} placeholder="e.g. 0.55" onKeyDown={blockNegativeKey} onChange={(e) => commitNonNegativeInput(e, (value) => updateField("organic_carbon_pct", value))} />
              </label>
            </div>
          </details>

          <details className="ml-collapsible">
            <summary>
              {t.optionalPractices}
              <span>{t.optionalPracticesSub} ▾</span>
            </summary>
            <div className="ml-collapsible-body ml-grid">
              <label className="ml-field">
                {t.irrAvail}
                <select value={draft.irrigation_availability} onChange={(e) => updateField("irrigation_availability", e.target.value as FarmMLDraft["irrigation_availability"])}>
                  <option value="">{t.notSure}</option>
                  <option value="none">None / Rainfed</option>
                  <option value="limited">Limited</option>
                  <option value="adequate">Adequate</option>
                </select>
              </label>
              <label className="ml-field">
                {t.irrType}
                <select value={draft.irrigation_type} onChange={(e) => updateField("irrigation_type", e.target.value)}>
                  <option value="">{t.notSure}</option>
                  <option value="rainfed">Rainfed</option>
                  <option value="canal">Canal</option>
                  <option value="well">Well / Borewell</option>
                  <option value="drip">Drip</option>
                  <option value="sprinkler">Sprinkler</option>
                  <option value="other">Other</option>
                </select>
              </label>
              <label className="ml-field">
                {t.fertType}
                <select value={draft.fertilizer_type} onChange={(e) => updateField("fertilizer_type", e.target.value)}>
                  <option value="">{t.notSure}</option>
                  <option value="urea">Urea</option>
                  <option value="dap">DAP</option>
                  <option value="mop">MOP</option>
                  <option value="npk_complex">NPK Complex</option>
                  <option value="organic">Organic</option>
                  <option value="none">None</option>
                </select>
              </label>
              <label className="ml-field">
                {t.fertQty}
                <input type="number" step="any" min="0" value={draft.fertilizer_quantity} placeholder="kg/ha" onKeyDown={blockNegativeKey} onChange={(e) => commitNonNegativeInput(e, (value) => updateField("fertilizer_quantity", value))} />
              </label>
              <label className="ml-field">
                {t.manureUsage}
                <select value={draft.organic_manure_usage} onChange={(e) => updateField("organic_manure_usage", e.target.value)}>
                  <option value="">{t.notSure}</option>
                  <option value="yes">{language === "en" ? "Yes" : "हाँ"}</option>
                  <option value="no">{language === "en" ? "No" : "नहीं"}</option>
                </select>
              </label>
              <label className="ml-field">
                {t.manureQty}
                <input type="number" step="any" min="0" value={draft.manure_quantity} onKeyDown={blockNegativeKey} onChange={(e) => commitNonNegativeInput(e, (value) => updateField("manure_quantity", value))} />
              </label>
              <label className="ml-field">
                {t.manureUnit}
                <select value={draft.manure_unit} onChange={(e) => updateField("manure_unit", e.target.value)}>
                  <option value="kg/ha">kg/ha</option>
                  <option value="quintal/ha">quintal/ha</option>
                  <option value="t/ha">tonne/ha</option>
                </select>
              </label>
              <label className="ml-field">
                {t.farmingMethod}
                <select value={draft.farming_method} onChange={(e) => updateField("farming_method", e.target.value)}>
                  <option value="">{t.notSure}</option>
                  <option value="conventional">Conventional</option>
                  <option value="mixed">Mixed</option>
                  <option value="organic">Organic</option>
                  <option value="natural">Natural</option>
                </select>
              </label>
              <label className="ml-field">
                {t.prevCrop}
                <select value={draft.previous_crop} onChange={(e) => updateField("previous_crop", e.target.value)}>
                  <option value="">{t.notSure}</option>
                  <option value="none">None / Fallow</option>
                  {catalogue?.crops.map((c) => (
                    <option key={c.crop_id} value={c.crop_id}>{language === "hi" ? c.name_hi : c.crop_name}</option>
                  ))}
                </select>
              </label>
            </div>
          </details>
        </div>

        {error && <p className="ml-error" role="alert">{error}</p>}

        <div className="ml-actions">
          <button type="submit" className="ml-primary-btn" disabled={loading || !catalogue}>
            {loading ? t.loading : `${t.submit} →`}
          </button>
        </div>
      </form>

      {result && (
        <section style={{ display: "grid", gap: 18 }} aria-live="polite">
          <div className="ml-eval-cards">
            {/* Independent Card 1: Crop Success model */}
            <article className="ml-result-card">
              <div className="ml-result-card-head">
                <div>
                  <span className="ml-hero-badge" style={{ marginBottom: 4 }}>CROP SUCCESS MODEL · {language === "hi" ? result.crop.name_hi : result.crop.crop_name}</span>
                  <h3>{t.p2Title}</h3>
                </div>
                <span className="ml-model-tag">{result.phase2_success.model_algorithm ?? "classifier"}</span>
              </div>

              {result.phase2_success.status === "available" && typeof result.phase2_success.productive_harvest_likelihood_pct === "number" ? (
                <>
                  <p className="ml-metric-label">{language === "hi" ? LIKELIHOOD_HI : EXACT_LIKELIHOOD_EN}</p>
                  <div className="ml-big-metric">
                    <strong>{result.phase2_success.productive_harvest_likelihood_pct.toFixed(1)}%</strong>
                  </div>
                  <div className="ml-meter" role="progressbar" aria-valuenow={result.phase2_success.productive_harvest_likelihood_pct} aria-valuemin={0} aria-valuemax={100}>
                    <div className="ml-meter-fill" style={{ width: `${Math.min(100, Math.max(0, result.phase2_success.productive_harvest_likelihood_pct))}%` }} />
                  </div>

                  {((result.phase2_success.top_positive_factors?.length ?? 0) > 0 || (result.phase2_success.top_negative_factors?.length ?? 0) > 0) && (
                    <div>
                      <small style={{ color: "#5e6e61", fontWeight: 600 }}>{t.positiveFactors} / {t.negativeFactors}</small>
                      <div className="ml-chips" style={{ marginTop: 6 }}>
                        {result.phase2_success.top_positive_factors?.map((f) => (
                          <span key={`p-${f.factor}`} className="ml-chip ml-chip-pos">↑ {prettyFactor(f.factor)} (+{(f.effect * 100).toFixed(1)}%)</span>
                        ))}
                        {result.phase2_success.top_negative_factors?.map((f) => (
                          <span key={`n-${f.factor}`} className="ml-chip ml-chip-neg">↓ {prettyFactor(f.factor)} ({(f.effect * 100).toFixed(1)}%)</span>
                        ))}
                      </div>
                    </div>
                  )}

                  {(result.phase2_success.missing_optional_inputs?.length ?? 0) > 0 && (
                    <div>
                      <small style={{ color: "#5e6e61", fontWeight: 600 }}>{t.missingHints}</small>
                      <div className="ml-chips" style={{ marginTop: 6 }}>
                        {result.phase2_success.missing_optional_inputs?.map((h) => (
                          <span key={h.input} className="ml-chip ml-chip-hint">ⓘ {h.message}</span>
                        ))}
                      </div>
                    </div>
                  )}
                </>
              ) : (
                <div className="ml-unavailable-box">{result.phase2_success.message || "Productive-harvest assessment unavailable."}</div>
              )}
            </article>

            {/* Independent Card 2: Yield Prediction model */}
            <article className="ml-result-card">
              <div className="ml-result-card-head">
                <div>
                  <span className="ml-hero-badge" style={{ marginBottom: 4 }}>
                    YIELD PREDICTION MODEL · {result.prediction_stage === "before_sowing" ? t.beforeSowing : t.duringGrowth}
                  </span>
                  <h3>{t.p3Title}</h3>
                </div>
                <span className="ml-model-tag">{result.phase3_yield.model_algorithm ?? "regressor"}</span>
              </div>

              {result.phase3_yield.status === "available" && result.phase3_yield.estimated_yield_t_ha !== null ? (
                <>
                  <div className="ml-big-metric">
                    <strong>{result.phase3_yield.estimated_yield_t_ha.toFixed(2)}</strong>
                    <span>t/ha</span>
                  </div>
                  <p className="ml-metric-label">{t.yieldUnit}</p>

                  <div className="ml-chips">
                    <span className="ml-chip ml-chip-src">
                      Weather: {result.phase3_yield.weather_data_source ?? "missing"}
                    </span>
                    {result.phase3_yield.elapsed_growing_days !== null && result.phase3_yield.elapsed_growing_days !== undefined && (
                      <span className="ml-chip ml-chip-src">
                        {t.elapsedDays}: {result.phase3_yield.elapsed_growing_days}d ({Math.round((result.phase3_yield.observation_progress_frac ?? 0) * 100)}%)
                      </span>
                    )}
                  </div>

                  {result.phase3_yield.estimated_total_production_tonnes !== null && (
                    <div className="ml-total-prod-box">
                      <small>{t.totalProdTitle}</small>
                      <strong>{result.phase3_yield.estimated_total_production_tonnes.toFixed(2)} tonnes</strong>
                      <p>{t.totalProdCalc}</p>
                    </div>
                  )}
                </>
              ) : (
                <div className="ml-unavailable-box">
                  <strong>{result.phase3_yield.message || t.yieldUnavailable}</strong>
                </div>
              )}
            </article>
          </div>

          <section className="ml-card">
            <h3 style={{ fontSize: 13.5, margin: "0 0 12px" }}>{t.provTitle}</h3>
            <div className="ml-provenance-grid">
              <div className="ml-prov-block">
                <h4>{t.farmerProvided}</h4>
                <p>{result.provenance.farmer_provided.join(", ") || t.none}</p>
              </div>
              <div className="ml-prov-block">
                <h4>{t.external}</h4>
                <p>{result.provenance.external.join(", ") || t.none}</p>
              </div>
              <div className="ml-prov-block">
                <h4>{t.derived}</h4>
                <p>{result.provenance.derived.join(", ") || t.none}</p>
              </div>
              <div className="ml-prov-block">
                <h4>{t.missing}</h4>
                <p>{(result.provenance.missing_optional ?? result.provenance.missing ?? []).join(", ") || t.none}</p>
              </div>
            </div>
          </section>
        </section>
      )}
    </section>
  );
}
