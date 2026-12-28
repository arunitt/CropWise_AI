import { useEffect, useMemo, useRef, useState } from "react";
import { buildPriceParams, fetchAllStoredPrices, type MarketPrice } from "./marketPrices";
import { SuggestionInput } from "./SuggestionInput";

type Language = "en" | "hi";
type Level = "country" | "state";
type SortKey = "min" | "modal" | "max";
const PAGE_SIZE = 25;

const copy = {
  en: {
    eyebrow: "MARKET INTELLIGENCE",
    title: "Compare crop prices across mandis",
    intro: "Choose a crop as the base item, then compare its reported minimum, modal and maximum prices across mandis — for the whole country or within one state.",
    crop: "Crop (base item) *",
    cropPlaceholder: "e.g. Wheat, Tomato, Onion",
    level: "Comparison level",
    wholeCountry: "Whole country (all India)",
    stateWise: "State-wise",
    state: "State",
    anyState: "Choose a state",
    mandiFilter: "Find a mandi or district",
    refresh: "Refresh prices",
    loading: "Loading reported mandi prices…",
    needCrop: "Select a crop to compare prices across mandis.",
    needState: "Select a state to see state-wise mandi prices.",
    noPrices: "No stored mandi prices were found for this crop. Try another crop.",
    loadError: "Mandi prices could not be loaded. Please try again.",
    summary: "Comparison summary",
    minPrice: "Minimum price",
    maxPrice: "Maximum price",
    avgModal: "Average modal price",
    mandis: "Mandis",
    states: "States",
    quotes: "Price quotes",
    arrivalDate: "Arrival date",
    mandiTable: "Mandi-wise comparison",
    stateTable: "State-wise summary",
    mandi: "Mandi",
    district: "District",
    min: "Min (₹/q)",
    modal: "Modal (₹/q)",
    max: "Max (₹/q)",
    quotesShort: "Quotes",
    highest: "Highest modal",
    lowest: "Lowest modal",
    trend: "Historical price trend",
    trendUnavailable: "Historical trend unavailable: stored records contain only one arrival date",
    trendNote: "Trends appear only when stored records include multiple arrival dates for the selected crop.",
    note: "Source: AGMARKNET stored records. Prices are reported wholesale ₹/quintal, not guaranteed farm-gate prices; records may include different varieties and grades.",
    recognized: "Recognized value",
    suggested: "Suggestions available",
    showOptions: "Show options",
    notFound: "No match found. You can still search.",
    unavailable: "Suggestions are unavailable. You can still search.",
    truncated: "Showing the first {n} price quotes.",
    showing: "Showing",
    of: "of",
    showMore: "Show 25 more mandis",
    showAll: "Show all mandis",
  },
  hi: {
    eyebrow: "बाजार बुद्धिमत्ता",
    title: "अलग-अलग मंडियों में फसल भाव की तुलना",
    intro: "फसल को आधार वस्तु चुनें, फिर दर्ज न्यूनतम, मोडल और अधिकतम भाव की मंडियों में तुलना करें — पूरे देश के लिए या किसी एक राज्य के भीतर।",
    crop: "फसल (आधार वस्तु) *",
    cropPlaceholder: "जैसे गेहूं, टमाटर, प्याज",
    level: "तुलना का स्तर",
    wholeCountry: "पूर्ण देश (अखिल भारतीय)",
    stateWise: "राज्यवार",
    state: "राज्य",
    anyState: "राज्य चुनें",
    mandiFilter: "मंडी या जिला खोजें",
    refresh: "भाव फिर से लोड करें",
    loading: "दर्ज मंडी भाव लोड हो रहे हैं…",
    needCrop: "मंडियों में भाव की तुलना के लिए फसल चुनें।",
    needState: "राज्यवार भाव देखने के लिए राज्य चुनें।",
    noPrices: "इस फसल के लिए कोई दर्ज मंडी भाव नहीं मिला। दूसरी फसल चुनें।",
    loadError: "मंडी भाव लोड नहीं हो सके। कृपया फिर कोशिश करें।",
    summary: "तुलना सारांश",
    minPrice: "न्यूनतम भाव",
    maxPrice: "अधिकतम भाव",
    avgModal: "औसत मोडल भाव",
    mandis: "मंडियां",
    states: "राज्य",
    quotes: "भाव रिकॉर्ड",
    arrivalDate: "आवक तिथि",
    mandiTable: "मंडीवार तुलना",
    stateTable: "राज्यवार सारांश",
    mandi: "मंडी",
    district: "जिला",
    min: "न्यूनतम (₹/क्विंटल)",
    modal: "मोडल (₹/क्विंटल)",
    max: "अधिकतम (₹/क्विंटल)",
    quotesShort: "रिकॉर्ड",
    highest: "उच्चतम मोडल",
    lowest: "न्यूनतम मोडल",
    trend: "ऐतिहासिक भाव प्रवृत्ति",
    trendUnavailable: "ऐतिहासिक प्रवृत्ति उपलब्ध नहीं: दर्ज रिकॉर्ड में केवल एक आवक तिथि है",
    trendNote: "प्रवृत्ति तभी दिखाई देती है जब चयनित फसल के दर्ज रिकॉर्ड में एक से अधिक आवक तिथियां हों।",
    note: "स्रोत: AGMARKNET दर्ज रिकॉर्ड। ये थोक भाव ₹/क्विंटल हैं, न कि निश्चित खेत-स्तरीय बिक्री भाव; रिकॉर्ड में अलग-अलग किस्में और ग्रेड शामिल हो सकते हैं।",
    recognized: "पहचाना गया मान",
    suggested: "सुझाव उपलब्ध हैं",
    showOptions: "विकल्प दिखाएं",
    notFound: "कोई मेल नहीं मिला। आप फिर भी खोज सकते हैं।",
    unavailable: "सुझाव उपलब्ध नहीं हैं। आप फिर भी खोज सकते हैं।",
    truncated: "केवल पहले {n} भाव रिकॉर्ड दिखाए जा रहे हैं।",
    showing: "दिखाए जा रहे हैं",
    of: "में से",
    showMore: "25 और मंडियां दिखाएं",
    showAll: "सभी मंडियां दिखाएं",
  },
} as const;

interface GroupSummary {
  key: string;
  state: string;
  district: string;
  market: string;
  min: number;
  max: number;
  modal: number;
  quotes: number;
}

function inr(value: number, language: Language): string {
  return new Intl.NumberFormat(language === "hi" ? "hi-IN" : "en-IN", { maximumFractionDigits: 2 }).format(value);
}

function prices(record: MarketPrice): { min: number; max: number; modal: number } | null {
  const nums = [record.min_price_inr_per_quintal, record.modal_price_inr_per_quintal, record.max_price_inr_per_quintal]
    .map((v) => Number(v))
    .filter((v) => Number.isFinite(v) && v >= 0);
  if (!nums.length) return null;
  const min = Number(record.min_price_inr_per_quintal);
  const max = Number(record.max_price_inr_per_quintal);
  const modal = Number(record.modal_price_inr_per_quintal);
  return {
    min: Number.isFinite(min) && min >= 0 ? min : Math.min(...nums),
    max: Number.isFinite(max) && max >= 0 ? max : Math.max(...nums),
    modal: Number.isFinite(modal) && modal >= 0 ? modal : nums.reduce((a, b) => a + b, 0) / nums.length,
  };
}

function aggregate(records: MarketPrice[], scope: "mandi" | "state"): GroupSummary[] {
  const groups = new Map<string, { mins: number[]; maxs: number[]; modals: number[]; state: string; district: string; market: string }>();
  for (const record of records) {
    const p = prices(record);
    if (!p) continue;
    const state = record.state ?? "";
    const district = record.district ?? "";
    const market = record.market ?? "";
    const key = scope === "state" ? state : `${state}|${district}|${market}`;
    if (!key) continue;
    const group = groups.get(key) ?? { mins: [], maxs: [], modals: [], state, district, market };
    group.mins.push(p.min);
    group.maxs.push(p.max);
    group.modals.push(p.modal);
    groups.set(key, group);
  }
  return Array.from(groups.entries()).map(([key, g]) => ({
    key,
    state: g.state,
    district: g.district,
    market: g.market,
    min: Math.min(...g.mins),
    max: Math.max(...g.maxs),
    modal: g.modals.reduce((a, b) => a + b, 0) / g.modals.length,
    quotes: g.modals.length,
  }));
}

function dateSummary(records: MarketPrice[]): Array<{ date: string; min: number; max: number; modal: number; quotes: number }> {
  const map = new Map<string, { mins: number[]; maxs: number[]; modals: number[] }>();
  for (const record of records) {
    const p = prices(record);
    if (!p || !record.arrival_date) continue;
    const group = map.get(record.arrival_date) ?? { mins: [], maxs: [], modals: [] };
    group.mins.push(p.min);
    group.maxs.push(p.max);
    group.modals.push(p.modal);
    map.set(record.arrival_date, group);
  }
  return Array.from(map.entries()).sort(([a], [b]) => a.localeCompare(b)).map(([date, g]) => ({
    date,
    min: Math.min(...g.mins),
    max: Math.max(...g.maxs),
    modal: g.modals.reduce((a, b) => a + b, 0) / g.modals.length,
    quotes: g.modals.length,
  }));
}

export function MarketIntelligencePanel({ language }: { language: Language }) {
  const t = copy[language];
  const [commodity, setCommodity] = useState("");
  const [level, setLevel] = useState<Level>("country");
  const [state, setState] = useState("");
  const [mandiQuery, setMandiQuery] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("modal");
  const [sortDesc, setSortDesc] = useState(true);
  const [records, setRecords] = useState<MarketPrice[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [truncated, setTruncated] = useState(false);
  const [reloadCount, setReloadCount] = useState(0);
  const [visibleCount, setVisibleCount] = useState(PAGE_SIZE);
  const requestId = useRef(0);

  useEffect(() => {
    if (!commodity.trim()) {
      requestId.current += 1;
      setRecords([]);
      setLoaded(false);
      setLoading(false);
      setError(false);
      return;
    }
    const id = ++requestId.current;
    setLoading(true);
    setError(false);
    const timer = window.setTimeout(async () => {
      try {
        const result = await fetchAllStoredPrices(buildPriceParams("", "", commodity.trim()));
        if (id !== requestId.current) return;
        setRecords(result.records);
        setTruncated(result.truncated);
        setLoaded(true);
      } catch {
        if (id !== requestId.current) return;
        setRecords([]);
        setError(true);
        setLoaded(true);
      } finally {
        if (id === requestId.current) setLoading(false);
      }
    }, 250);
    return () => { window.clearTimeout(timer); requestId.current += 1; };
  }, [commodity, reloadCount]);

  const states = useMemo(() => Array.from(new Set(records.map((r) => r.state).filter((s): s is string => !!s))).sort((a, b) => a.localeCompare(b)), [records]);
  useEffect(() => {
    if (level === "state" && !state && states.length) setState(states[0]);
    if (level === "country" && state) setState("");
  }, [level, states, state]);

  const scopedRecords = useMemo(() => level === "state" && state ? records.filter((r) => r.state === state) : records, [records, level, state]);
  const query = mandiQuery.trim().toLowerCase();
  const filteredRecords = useMemo(() => query
    ? scopedRecords.filter((r) => [r.market, r.district, r.state].some((v) => v?.toLowerCase().includes(query)))
    : scopedRecords, [scopedRecords, query]);

  const mandiRows = useMemo(() => aggregate(filteredRecords, "mandi").sort((a, b) => (sortDesc ? b[sortKey] - a[sortKey] : a[sortKey] - b[sortKey]) || a.market.localeCompare(b.market)), [filteredRecords, sortKey, sortDesc]);
  const visibleMandiRows = useMemo(() => mandiRows.slice(0, visibleCount), [mandiRows, visibleCount]);
  const stateRows = useMemo(() => aggregate(scopedRecords, "state").sort((a, b) => b.modal - a.modal), [scopedRecords]);
  const trendRows = useMemo(() => dateSummary(scopedRecords), [scopedRecords]);
  useEffect(() => { setVisibleCount(PAGE_SIZE); }, [commodity, level, state, mandiQuery, reloadCount]);

  const validPrices = filteredRecords.map(prices).filter((p): p is NonNullable<typeof p> => p !== null);
  const summary = validPrices.length ? {
    min: Math.min(...validPrices.map((p) => p.min)),
    max: Math.max(...validPrices.map((p) => p.max)),
    modal: validPrices.reduce((s, p) => s + p.modal, 0) / validPrices.length,
    mandis: new Set(filteredRecords.map((r) => r.market).filter(Boolean)).size,
    states: new Set(filteredRecords.map((r) => r.state).filter(Boolean)).size,
    quotes: validPrices.length,
  } : null;
  const dates = Array.from(new Set(scopedRecords.map((r) => r.arrival_date).filter(Boolean))).sort();
  const highestModal = mandiRows.length ? Math.max(...mandiRows.map((r) => r.modal)) : null;
  const lowestModal = mandiRows.length ? Math.min(...mandiRows.map((r) => r.modal)) : null;
  const maxTrendModal = trendRows.length ? Math.max(...trendRows.map((r) => r.modal)) : 0;
  const suggestionLabels = { recognized: t.recognized, suggested: t.suggested, notFound: t.notFound, unavailable: t.unavailable, showOptions: t.showOptions };

  function sortBy(key: SortKey) {
    if (sortKey === key) setSortDesc((v) => !v);
    else { setSortKey(key); setSortDesc(true); }
  }

  const sortClass = (key: SortKey) => `sort-button${sortKey === key ? " is-active" : ""}`;

  return (
    <section className="farmer-panel market-intelligence-panel" aria-labelledby="market-intel-title">
      <header className="farmer-heading market-hero">
        <p className="farmer-eyebrow">{t.eyebrow}</p>
        <h2 id="market-intel-title">{t.title}</h2>
        <p>{t.intro}</p>
      </header>

      <div className="market-intel-controls-card">
        <div className="farmer-grid market-intel-controls">
          <SuggestionInput field="commodity" label={t.crop} placeholder={t.cropPlaceholder} value={commodity}
            onChange={(value) => { setCommodity(value); setMandiQuery(""); }} labels={suggestionLabels} />
          <label className="field">{t.level}<select value={level} onChange={(e) => setLevel(e.target.value as Level)}>
            <option value="country">{t.wholeCountry}</option>
            <option value="state">{t.stateWise}</option>
          </select></label>
          {level === "state" && <label className="field">{t.state}<select value={state} onChange={(e) => setState(e.target.value)}>
            <option value="">{t.anyState}</option>
            {states.map((s) => <option key={s} value={s}>{s}</option>)}
          </select></label>}
          <label className="field">{t.mandiFilter}<input autoComplete="off" value={mandiQuery} placeholder={t.mandiFilter} onChange={(e) => setMandiQuery(e.target.value)} /></label>
        </div>
        <div className="market-intel-actions">
          <button type="button" className="search-button" disabled={loading || !commodity.trim()} onClick={() => setReloadCount((n) => n + 1)}>
            <span>{loading ? t.loading : t.refresh}</span>{!loading && <span className="button-arrow" aria-hidden="true">→</span>}
          </button>
          <div className="market-intel-feedback" aria-live="polite">
            {loading && <p className="farmer-note" role="status">{t.loading}</p>}
            {error && <p className="farmer-error" role="alert">{t.loadError}</p>}
            {!commodity.trim() && !error && <p className="farmer-note">{t.needCrop}</p>}
            {commodity.trim() && level === "state" && !state && states.length === 0 && loaded && !error && <p className="farmer-note">{t.needState}</p>}
            {loaded && !error && !loading && scopedRecords.length === 0 && <p className="farmer-note">{t.noPrices}</p>}
            {truncated && <p className="farmer-note">{t.truncated.replace("{n}", inr(records.length, language))}</p>}
          </div>
        </div>
      </div>

      {summary && !error && <>
        <section className="market-intel-card market-intel-summary" aria-label={t.summary}>
          <div className="market-intel-section-head">
            <div>
              <h3>{t.summary}</h3>
              <p className="market-intel-scope">{level === "state" && state ? state : t.wholeCountry}</p>
            </div>
            <span className="market-count-badge">{inr(summary.quotes, language)} {t.quotesShort}</span>
          </div>
          <div className="market-intel-metrics">
            <article className="market-stat market-stat-price"><small>{t.minPrice}</small><strong>₹ {inr(summary.min, language)}</strong></article>
            <article className="market-stat market-stat-price is-highlight"><small>{t.avgModal}</small><strong>₹ {inr(summary.modal, language)}</strong></article>
            <article className="market-stat market-stat-price"><small>{t.maxPrice}</small><strong>₹ {inr(summary.max, language)}</strong></article>
            <article className="market-stat"><small>{t.mandis}</small><strong>{inr(summary.mandis, language)}</strong></article>
            <article className="market-stat"><small>{t.states}</small><strong>{inr(summary.states, language)}</strong></article>
            <article className="market-stat"><small>{t.arrivalDate}</small><strong>{dates.join(", ") || "—"}</strong></article>
          </div>
        </section>

        {mandiRows.length > 0 && <section className="market-intel-card" aria-label={t.mandiTable}>
          <div className="market-intel-section-head">
            <h3>{t.mandiTable}</h3>
            <span className="market-count-badge">{inr(mandiRows.length, language)} {t.mandis}</span>
          </div>
          <div className="table-scroll market-table-wrap">
            <table className="profit-table market-table">
              <thead><tr>
                <th>{t.mandi}</th><th>{t.district}</th>{level === "country" && <th>{t.state}</th>}
                <th className="numeric"><button type="button" className={sortClass("min")} onClick={() => sortBy("min")}>{t.min} {sortKey === "min" ? (sortDesc ? "↓" : "↑") : ""}</button></th>
                <th className="numeric"><button type="button" className={sortClass("modal")} onClick={() => sortBy("modal")}>{t.modal} {sortKey === "modal" ? (sortDesc ? "↓" : "↑") : ""}</button></th>
                <th className="numeric"><button type="button" className={sortClass("max")} onClick={() => sortBy("max")}>{t.max} {sortKey === "max" ? (sortDesc ? "↓" : "↑") : ""}</button></th>
                <th className="numeric">{t.quotesShort}</th>
              </tr></thead>
              <tbody>
                {visibleMandiRows.map((row) => <tr key={row.key}>
                  <td>{row.market || "—"}{row.modal === highestModal && <span className="market-extreme">{t.highest}</span>}{row.modal === lowestModal && <span className="market-extreme low">{t.lowest}</span>}</td>
                  <td>{row.district || "—"}</td>
                  {level === "country" && <td>{row.state || "—"}</td>}
                  <td className="numeric">₹ {inr(row.min, language)}</td>
                  <td className="numeric modal-price">₹ {inr(row.modal, language)}</td>
                  <td className="numeric">₹ {inr(row.max, language)}</td>
                  <td className="numeric">{inr(row.quotes, language)}</td>
                </tr>)}
              </tbody>
            </table>
          </div>
          {mandiRows.length > visibleMandiRows.length && <div className="market-show-more">
            <span>{t.showing} {inr(visibleMandiRows.length, language)} {t.of} {inr(mandiRows.length, language)}</span>
            <div>
              <button type="button" className="market-secondary-button" onClick={() => setVisibleCount((count) => Math.min(mandiRows.length, count + PAGE_SIZE))}>{t.showMore}</button>
              <button type="button" className="market-secondary-button" onClick={() => setVisibleCount(mandiRows.length)}>{t.showAll}</button>
            </div>
          </div>}
        </section>}

        {level === "country" && stateRows.length > 0 && <section className="market-intel-card" aria-label={t.stateTable}>
          <div className="market-intel-section-head">
            <h3>{t.stateTable}</h3>
            <span className="market-count-badge">{inr(stateRows.length, language)} {t.states}</span>
          </div>
          <div className="table-scroll market-table-wrap">
            <table className="profit-table market-table">
              <thead><tr><th>{t.state}</th><th className="numeric">{t.min}</th><th className="numeric">{t.modal}</th><th className="numeric">{t.max}</th><th className="numeric">{t.mandis}</th><th className="numeric">{t.quotesShort}</th></tr></thead>
              <tbody>
                {stateRows.map((row) => <tr key={row.key}>
                  <td>{row.state || "—"}</td>
                  <td className="numeric">₹ {inr(row.min, language)}</td>
                  <td className="numeric modal-price">₹ {inr(row.modal, language)}</td>
                  <td className="numeric">₹ {inr(row.max, language)}</td>
                  <td className="numeric">{inr(new Set(filteredRecords.filter((r) => r.state === row.state).map((r) => r.market)).size, language)}</td>
                  <td className="numeric">{inr(row.quotes, language)}</td>
                </tr>)}
              </tbody>
            </table>
          </div>
        </section>}

        <section className="market-intel-card" aria-label={t.trend}>
          <div className="market-intel-section-head">
            <h3>{t.trend}</h3>
          </div>
          {trendRows.length > 1 ? <>
            <div className="table-scroll market-table-wrap">
              <table className="profit-table market-table">
                <thead><tr><th>{t.arrivalDate}</th><th className="numeric">{t.min}</th><th className="numeric">{t.modal}</th><th className="numeric">{t.max}</th><th className="numeric">{t.quotesShort}</th></tr></thead>
                <tbody>{trendRows.map((row) => <tr key={row.date}>
                  <td>{row.date}</td>
                  <td className="numeric">₹ {inr(row.min, language)}</td>
                  <td className="numeric modal-price">₹ {inr(row.modal, language)}</td>
                  <td className="numeric">₹ {inr(row.max, language)}</td>
                  <td className="numeric">{inr(row.quotes, language)}</td>
                </tr>)}</tbody>
              </table>
            </div>
            <div className="market-trend-bars" aria-hidden="true">
              {trendRows.map((row) => <div className="market-trend-row" key={row.date}>
                <span>{row.date}</span>
                <div className="market-trend-track"><div className="market-trend-fill" style={{ width: `${maxTrendModal > 0 ? (row.modal / maxTrendModal) * 100 : 0}%` }} /></div>
                <strong>₹ {inr(row.modal, language)}</strong>
              </div>)}
            </div>
          </> : <div className="trend-empty">
            <span className="trend-empty-icon" aria-hidden="true">↗</span>
            <div>
              <strong>{t.trendUnavailable}</strong>
              <p>{dates[0] ? `${t.arrivalDate}: ${dates[0]}. ` : ""}{t.trendNote}</p>
            </div>
          </div>}
        </section>

        <p className="market-footnote"><span className="info-icon" aria-hidden="true">i</span><span>{t.note}</span></p>
      </>}
    </section>
  );
}
