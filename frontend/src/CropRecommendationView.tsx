import { useEffect, useMemo, useRef, useState, type FormEvent } from "react";
import {
  emptyFarmMLDraft,
  fetchCropRecommendations,
  MLApiError,
  type CropRecommendationsResponse,
  type FarmMLDraft,
  type MLCatalogue,
  type RecommendationItem,
  type Season,
} from "./mlApi";
import { blockNegativeKey, commitNonNegativeInput } from "./inputValidation";
import "./mlViews.css";

type Language = "en" | "hi";

const EXACT_LIKELIHOOD_EN = "Model-estimated productive-harvest likelihood";
const LIKELIHOOD_HI = "मॉडल द्वारा अनुमानित उत्पादक उपज की संभावना";

const copy = {
  en: {
    badge: "Find the Right Crops for Your Farm",
    title: "Find Suitable Crops",
    intro: "Enter your state, district, and season to rank supported crops by productive-harvest likelihood. Optional soil, water, and farming details refine the assessment.",
    step1: "Location & Season",
    step1Sub: "Required fields to filter supported crops for your region.",
    state: "State / UT",
    district: "District",
    season: "Growing season",
    choose: "Select…",
    optionalSoil: "Optional: Soil characteristics & lab values",
    optionalSoilSub: "Leave blank if unknown",
    soilType: "Soil texture",
    soilGroup: "Regional soil group",
    soilPh: "Soil pH (0–14)",
    nitrogen: "Nitrogen (N, kg/ha)",
    phosphorus: "Phosphorus (P, kg/ha)",
    potassium: "Potassium (K, kg/ha)",
    organicCarbon: "Organic carbon (%)",
    optionalPractices: "Optional: Water & farming details",
    optionalPracticesSub: "Leave blank if unknown",
    irrigation: "Irrigation source",
    fertType: "Fertilizer type",
    fertQty: "Fertilizer quantity (kg/ha)",
    manureUsage: "Organic manure used?",
    manureQty: "Manure quantity",
    manureUnit: "Manure unit",
    farmingMethod: "Farming method",
    landPrep: "Land preparation",
    prevCrop: "Previous crop",
    submit: "Find Suitable Crops",
    loading: "Ranking crops with the Crop Success model…",
    requiredErr: "Please select State, District, and Season to continue.",
    phErr: "Soil pH must be between 0 and 14.",
    catalogueErr: "Could not load the supported crop catalogue. Please check that the backend is running.",
    resultsTitle: "Ranked crop recommendations",
    resultsMeta: "supported crops evaluated with the Crop Success model only (no yield predictions shown here).",
    noCrops: "Predictions are unavailable for the selected state and season because no supported crops match.",
    tieLabel: "Tie",
    rankPrefix: "#",
    positiveFactors: "Supporting model factors",
    negativeFactors: "Limiting model factors",
    missingHints: "Optional info that may refine this assessment",
    evaluateBtn: "Evaluate this crop",
    showMore: "Show More",
    showLess: "Show Top 5 Only",
    provTitle: "Data provenance summary",
    farmerProvided: "Farmer-provided",
    external: "External / regional",
    derived: "Derived",
    missing: "Missing (optional)",
    none: "None",
    notSure: "Not sure / unknown",
  },
  hi: {
    badge: "अपने खेत के लिए सही फसलें खोजें",
    title: "उपयुक्त फसलें खोजें",
    intro: "अपना राज्य, ज़िला और मौसम चुनें ताकि समर्थित फसलों को उत्पादक उपज की संभावना के अनुसार क्रमबद्ध किया जा सके। मिट्टी, पानी और खेती की वैकल्पिक जानकारी आकलन बेहतर कर सकती है।",
    step1: "स्थान और मौसम",
    step1Sub: "अपने क्षेत्र की समर्थित फसलें चुनने के लिए आवश्यक।",
    state: "राज्य / केंद्र शासित प्रदेश",
    district: "ज़िला",
    season: "फसल का मौसम",
    choose: "चुनें…",
    optionalSoil: "वैकल्पिक: मिट्टी की जानकारी और जाँच मान",
    optionalSoilSub: "पता न हो तो खाली छोड़ें",
    soilType: "मिट्टी की बनावट",
    soilGroup: "क्षेत्रीय मिट्टी समूह",
    soilPh: "मिट्टी pH (0–14)",
    nitrogen: "नाइट्रोजन (N, किग्रा/हे.)",
    phosphorus: "फॉस्फोरस (P, किग्रा/हे.)",
    potassium: "पोटैशियम (K, किग्रा/हे.)",
    organicCarbon: "जैविक कार्बन (%)",
    optionalPractices: "वैकल्पिक: सिंचाई और खेती के तरीके",
    optionalPracticesSub: "पता न हो तो खाली छोड़ें",
    irrigation: "सिंचाई स्रोत",
    fertType: "उर्वरक प्रकार",
    fertQty: "उर्वरक मात्रा (किग्रा/हे.)",
    manureUsage: "जैविक खाद का उपयोग?",
    manureQty: "खाद की मात्रा",
    manureUnit: "खाद इकाई",
    farmingMethod: "खेती का तरीका",
    landPrep: "भूमि तैयारी",
    prevCrop: "पिछली फसल",
    submit: "उपयुक्त फसलें खोजें",
    loading: "क्रॉप सक्सेस मॉडल से फसलों की रैंकिंग हो रही है…",
    requiredErr: "कृपया आगे बढ़ने के लिए राज्य, ज़िला और मौसम चुनें।",
    phErr: "मिट्टी का pH 0 से 14 के बीच होना चाहिए।",
    catalogueErr: "समर्थित फसल सूची लोड नहीं हो सकी। कृपया जाँचें कि बैकएंड चालू है।",
    resultsTitle: "क्रमबद्ध फसल सुझाव",
    resultsMeta: "समर्थित फसलों का मूल्यांकन केवल क्रॉप सक्सेस मॉडल से हुआ (यहाँ उपज अनुमान नहीं दिखाया जाता)।",
    noCrops: "चुने गए राज्य और मौसम के लिए कोई समर्थित फसल उपलब्ध नहीं है।",
    tieLabel: "बराबरी",
    rankPrefix: "#",
    positiveFactors: "सहायक मॉडल कारक",
    negativeFactors: "सीमित करने वाले कारक",
    missingHints: "वैकल्पिक जानकारी जो आकलन सुधार सकती है",
    evaluateBtn: "इस फसल का मूल्यांकन करें",
    showMore: "और दिखाएँ",
    showLess: "केवल शीर्ष 5 दिखाएँ",
    provTitle: "डेटा स्रोत सारांश",
    farmerProvided: "किसान द्वारा दी गई",
    external: "बाहरी / क्षेत्रीय",
    derived: "व्युत्पन्न",
    missing: "अनुपलब्ध (वैकल्पिक)",
    none: "कोई नहीं",
    notSure: "पता नहीं",
  },
} satisfies Record<Language, Record<string, string>>;

function prettyFactor(name: string): string {
  return name.replaceAll("_", " ");
}

export function CropRecommendationView({
  language,
  catalogue,
  catalogueError,
  defaultState,
  defaultDistrict,
  defaultRevision,
  onEvaluateCrop,
}: {
  language: Language;
  catalogue: MLCatalogue | null;
  catalogueError: string;
  defaultState: string;
  defaultDistrict: string;
  defaultRevision: number;
  onEvaluateCrop: (cropId: string, draft: FarmMLDraft) => void;
}) {
  const t = copy[language];
  const [draft, setDraft] = useState<FarmMLDraft>(() => emptyFarmMLDraft(defaultState, defaultDistrict));
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState<CropRecommendationsResponse | null>(null);
  const [showAll, setShowAll] = useState(false);
  const previousDefaultRevision = useRef(defaultRevision);

  useEffect(() => {
    if (previousDefaultRevision.current === defaultRevision) return;
    previousDefaultRevision.current = defaultRevision;
    setDraft((current) => ({ ...current, state: defaultState, district: defaultDistrict }));
    setError("");
    setResult(null);
    setShowAll(false);
  }, [defaultRevision, defaultState, defaultDistrict]);

  const selectedStateObj = useMemo(
    () => catalogue?.states.find((s) => s.state.toLowerCase() === draft.state.toLowerCase()) ?? null,
    [catalogue, draft.state],
  );
  const districts = selectedStateObj?.districts ?? [];
  const seasons: Season[] = catalogue?.seasons ?? ["Kharif", "Rabi", "Zaid", "Perennial"];

  function updateField<K extends keyof FarmMLDraft>(key: K, value: FarmMLDraft[K]) {
    setDraft((curr) => ({ ...curr, [key]: value }));
    setError("");
  }

  async function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    if (!draft.state.trim() || !draft.district.trim() || !draft.season) {
      setError(t.requiredErr);
      return;
    }
    if (draft.soil_ph.trim()) {
      const ph = Number(draft.soil_ph);
      if (!Number.isFinite(ph) || ph < 0 || ph > 14) {
        setError(t.phErr);
        return;
      }
    }
    setLoading(true);
    setResult(null);
    setShowAll(false);
    try {
      const data = await fetchCropRecommendations(draft);
      setResult(data);
    } catch (err) {
      setError(err instanceof MLApiError ? err.message : t.catalogueErr);
    } finally {
      setLoading(false);
    }
  }

  const visibleRecommendations: RecommendationItem[] = result
    ? showAll
      ? result.recommendations
      : result.recommendations.slice(0, 5)
    : [];
  const remainingCount = result ? Math.max(0, result.recommendations.length - 5) : 0;

  return (
    <section className="ml-journey" aria-labelledby="rec-view-title">
      <header className="ml-hero">
        <div>
          <span className="ml-hero-badge">{t.badge}</span>
          <h1 id="rec-view-title">{t.title}</h1>
          <p>{t.intro}</p>
        </div>
        <div className="ml-hero-mark" aria-hidden="true">🌱</div>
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

        <div className="ml-grid">
          <label className="ml-field">
            <span>{t.state}<span className="ml-req">*</span></span>
            <select
              value={draft.state}
              onChange={(e) => setDraft((c) => ({ ...c, state: e.target.value, district: "" }))}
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
              onChange={(e) => updateField("season", e.target.value as Season | "")}
            >
              <option value="">{t.choose}</option>
              {seasons.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
          </label>
        </div>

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
                {t.soilGroup}
                <select value={draft.regional_soil_group} onChange={(e) => updateField("regional_soil_group", e.target.value)}>
                  <option value="">{t.notSure}</option>
                  {["Alluvial", "Black", "Red", "Desert Soil", "Saline/Alkaline", "Other"].map((x) => (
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
                {t.irrigation}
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
                {t.landPrep}
                <select value={draft.land_preparation_method} onChange={(e) => updateField("land_preparation_method", e.target.value)}>
                  <option value="">{t.notSure}</option>
                  <option value="ploughing">Ploughing</option>
                  <option value="minimum_tillage">Minimum tillage</option>
                  <option value="zero_tillage">Zero tillage</option>
                  <option value="raised_bed">Raised bed</option>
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
        <section className="ml-card" aria-live="polite">
          <div className="ml-step-header">
            <span className="ml-step-num">2</span>
            <div>
              <h2>{t.resultsTitle} — {result.district}, {result.state} ({result.season})</h2>
              <p>{result.total_supported_crops} {t.resultsMeta}</p>
            </div>
          </div>

          {result.status === "no_supported_crops" || result.recommendations.length === 0 ? (
            <div className="ml-empty">{result.message || t.noCrops}</div>
          ) : (
            <>
              <div className="ml-rec-list">
                {visibleRecommendations.map((item) => (
                  <article className="ml-rec-card" key={item.crop_id}>
                    <div className="ml-rec-top">
                      <div className="ml-rec-identity">
                        <span className="ml-rank-badge">{t.rankPrefix}{item.rank}</span>
                        <div>
                          <h3>
                            {language === "hi" ? item.name_hi : item.crop_name}
                            {item.is_tied && <span className="ml-tie-pill">{t.tieLabel}</span>}
                          </h3>
                          <small>{item.crop_category.replaceAll("_", " ")} · {item.cycle_type}</small>
                        </div>
                      </div>

                      <div className="ml-prob-box">
                        <strong>{item.productive_harvest_likelihood_pct.toFixed(1)}%</strong>
                        <small>{language === "hi" ? LIKELIHOOD_HI : EXACT_LIKELIHOOD_EN}</small>
                      </div>
                    </div>

                    <div className="ml-meter" role="progressbar" aria-valuenow={item.productive_harvest_likelihood_pct} aria-valuemin={0} aria-valuemax={100}>
                      <div className="ml-meter-fill" style={{ width: `${Math.min(100, Math.max(0, item.productive_harvest_likelihood_pct))}%` }} />
                    </div>

                    {(item.top_positive_factors.length > 0 || item.top_negative_factors.length > 0) && (
                      <div className="ml-chips">
                        {item.top_positive_factors.map((f) => (
                          <span key={`p-${f.factor}`} className="ml-chip ml-chip-pos">↑ {prettyFactor(f.factor)} (+{(f.effect * 100).toFixed(1)}%)</span>
                        ))}
                        {item.top_negative_factors.map((f) => (
                          <span key={`n-${f.factor}`} className="ml-chip ml-chip-neg">↓ {prettyFactor(f.factor)} ({(f.effect * 100).toFixed(1)}%)</span>
                        ))}
                      </div>
                    )}

                    <div className="ml-rec-footer">
                      <div className="ml-chips">
                        {item.missing_optional_inputs.slice(0, 2).map((h) => (
                          <span key={h.input} className="ml-chip ml-chip-hint">ⓘ {h.message}</span>
                        ))}
                      </div>
                      <button
                        type="button"
                        className="ml-secondary-btn"
                        onClick={() => onEvaluateCrop(item.crop_id, draft)}
                      >
                        {t.evaluateBtn} →
                      </button>
                    </div>
                  </article>
                ))}
              </div>

              {remainingCount > 0 && (
                <div className="ml-actions">
                  <button type="button" className="ml-secondary-btn" onClick={() => setShowAll((v) => !v)}>
                    {showAll ? t.showLess : `${t.showMore} (+${remainingCount})`}
                  </button>
                </div>
              )}

              {result.provenance && (
                <div style={{ marginTop: 18 }}>
                  <h3 style={{ fontSize: 13, marginBottom: 10 }}>{t.provTitle}</h3>
                  <div className="ml-provenance-grid">
                    <div className="ml-prov-block">
                      <h4>{t.farmerProvided}</h4>
                      <p>{result.provenance.farmer_provided.join(", ") || t.none}</p>
                    </div>
                    <div className="ml-prov-block">
                      <h4>{t.external} / {t.derived}</h4>
                      <p>{[...result.provenance.external, ...result.provenance.derived].join(", ") || t.none}</p>
                    </div>
                    <div className="ml-prov-block" style={{ gridColumn: "1 / -1" }}>
                      <h4>{t.missing}</h4>
                      <p>{(result.provenance.missing ?? []).join(", ") || t.none}</p>
                    </div>
                  </div>
                </div>
              )}
            </>
          )}
        </section>
      )}
    </section>
  );
}
