import { useEffect, useRef, useState, type FormEvent } from "react";
import { buildPriceParams, estimateYieldValue, fetchStoredPrices, toQuintals, type YieldUnit } from "./marketPrices";
import { SuggestionInput } from "./SuggestionInput";
import { blockNegativeKey, commitNonNegativeInput } from "./inputValidation";

type Language = "en" | "hi";
type PriceMode = "mandi" | "manual";

const copy = {
  en: {
    eyebrow: "FARM ECONOMICS",
    title: "Cost & Return",
    intro: "Enter your costs and expected quantity to see estimated return, profit or loss, and break-even.",
    location: "Crop and market",
    state: "State",
    district: "District",
    mandi: "Mandi (optional)",
    anyMandi: "Any mandi",
    crop: "Crop",
    cropRequired: "Crop *",
    cropPlaceholder: "e.g. Wheat, Bajra",
    fetchPrices: "Show mandi prices",
    fetching: "Loading prices…",
    quantity: "Expected harvest / quantity to sell",
    unit: "Unit",
    quintal: "Quintal",
    kg: "kg",
    tonne: "Tonne",
    costs: "Investment (₹) — leave blank for 0",
    seeds: "Seeds",
    fertilizer: "Fertilizer",
    labor: "Labor",
    irrigation: "Irrigation",
    other: "Other",
    totalInvestment: "Total investment",
    priceBasis: "Price basis",
    useMandi: "Use mandi price (recommended)",
    useManual: "Enter my price",
    useMandiHint: "Uses the latest reported mandi range for your crop and location.",
    useManualHint: "Compare returns at a price you expect to receive.",
    autoRates: "Mandi rates refresh automatically when the crop or location changes.",
    manualPrice: "My price (₹/quintal)",
    results: "Estimated result",
    grossReturn: "Gross return (sale value)",
    netReturn: "Net return (profit / loss)",
    profit: "Profit",
    loss: "Loss",
    breakeven: "Break-even",
    breakevenPrice: "Break-even price",
    breakevenQty: "Break-even quantity",
    min: "Minimum",
    avg: "Average (modal)",
    max: "Maximum",
    priceUsed: "Price used",
    perQuintal: "₹/quintal",
    records: "Price records used",
    latestDate: "Latest arrival date",
    source: "Source",
    noPrices: "No mandi prices found for this selection. Try another crop or location, or enter your price manually.",
    needCrop: "Select a crop to load mandi prices.",
    loadingRates: "Loading mandi rates for the selected crop…",
    needQuantity: "Enter a harvest quantity to calculate return.",
    needManualPrice: "Enter your price per quintal.",
    basisMandi: "Mandi price",
    basis: "Price basis",
    note: "Estimate only: based on reported market prices or the price you entered. Not a guaranteed sale price. Actual return depends on quality, transport, local charges, and other costs.",
    recognized: "Recognized value",
    suggested: "Suggestions available",
    showOptions: "Show options",
    notFound: "No match found. You can still search.",
    unavailable: "Suggestions are unavailable. You can still search.",
    loadError: "Stored prices could not be loaded. Check the local database and try again.",
  },
  hi: {
    eyebrow: "खेती अर्थशास्त्र",
    title: "लागत और लाभ",
    intro: "अपनी लागत और अनुमानित मात्रा भरें ताकि अनुमानित वापसी, लाभ/हानि और ब्रेक-ईवन देख सकें।",
    location: "फसल और मंडी",
    state: "राज्य",
    district: "जिला",
    mandi: "मंडी (वैकल्पिक)",
    anyMandi: "कोई भी मंडी",
    crop: "फसल",
    cropRequired: "फसल *",
    cropPlaceholder: "जैसे गेहूं, बाजरा",
    fetchPrices: "मंडी भाव देखें",
    fetching: "भाव लोड हो रहे हैं…",
    quantity: "अनुमानित उपज / बेचने की मात्रा",
    unit: "इकाई",
    quintal: "क्विंटल",
    kg: "किलो",
    tonne: "टन",
    costs: "निवेश (₹) — खाली छोड़ें तो 0 माना जाएगा",
    seeds: "बीज",
    fertilizer: "खाद",
    labor: "मजदूरी",
    irrigation: "सिंचाई",
    other: "अन्य",
    totalInvestment: "कुल निवेश",
    priceBasis: "भाव का आधार",
    useMandi: "मंडी भाव उपयोग करें (अनुशंसित)",
    useManual: "अपना भाव डालें",
    useMandiHint: "आपकी फसल और स्थान के नवीनतम दर्ज मंडी भाव-दायरे का उपयोग करता है।",
    useManualHint: "अपेक्षित प्राप्त भाव पर वापसी की तुलना करें।",
    autoRates: "फसल या स्थान बदलने पर मंडी भाव अपने आप अपडेट होते हैं।",
    manualPrice: "मेरा भाव (₹/क्विंटल)",
    results: "अनुमानित परिणाम",
    grossReturn: "कुल वापसी (बिक्री मूल्य)",
    netReturn: "शुद्ध लाभ / हानि",
    profit: "लाभ",
    loss: "हानि",
    breakeven: "ब्रेक-ईवन",
    breakevenPrice: "ब्रेक-ईवन भाव",
    breakevenQty: "ब्रेक-ईवन मात्रा",
    min: "न्यूनतम",
    avg: "औसत (मोडल)",
    max: "अधिकतम",
    priceUsed: "उपयोग किया गया भाव",
    perQuintal: "₹/क्विंटल",
    records: "उपयोग किए गए भाव रिकॉर्ड",
    latestDate: "नवीनतम आवक तिथि",
    source: "स्रोत",
    noPrices: "इस चयन के लिए मंडी भाव नहीं मिले। दूसरी फसल/स्थान चुनें, या अपना भाव स्वयं डालें।",
    needCrop: "मंडी भाव लोड करने के लिए फसल चुनें।",
    loadingRates: "चयनित फसल के लिए मंडी भाव लोड हो रहे हैं…",
    needQuantity: "वापसी निकालने के लिए उपज मात्रा भरें।",
    needManualPrice: "प्रति क्विंटल अपना भाव भरें।",
    basisMandi: "मंडी भाव",
    basis: "भाव का आधार",
    note: "केवल अनुमान: दर्ज मंडी भाव या आपके दिए भाव पर आधारित। यह बिक्री की गारंटी नहीं है। वास्तविक लाभ/हानि गुणवत्ता, ढुलाई, स्थानीय शुल्क और अन्य खर्चों पर निर्भर करती है।",
    recognized: "पहचाना गया मान",
    suggested: "सुझाव उपलब्ध हैं",
    showOptions: "विकल्प दिखाएं",
    notFound: "कोई मेल नहीं मिला। आप फिर भी खोज सकते हैं।",
    unavailable: "सुझाव उपलब्ध नहीं हैं। आप फिर भी खोज सकते हैं।",
    loadError: "सहेजे गए भाव लोड नहीं हो सके। स्थानीय डेटाबेस जांचें और फिर कोशिश करें।",
  },
} as const;

function inr(value: number, language: Language): string {
  return new Intl.NumberFormat(language === "hi" ? "hi-IN" : "en-IN", { maximumFractionDigits: 2 }).format(value);
}

function num(value: number, language: Language): string {
  return new Intl.NumberFormat(language === "hi" ? "hi-IN" : "en-IN", { maximumFractionDigits: 2 }).format(value);
}

function parseAmount(raw: string): number {
  const n = Number(raw.replace(",", "."));
  return Number.isFinite(n) && n > 0 ? n : 0;
}

export function ProfitReturnPanel({ language, defaultState, defaultDistrict, defaultRevision }: { language: Language; defaultState: string; defaultDistrict: string; defaultRevision: number }) {
  const t = copy[language];
  const [state, setState] = useState(defaultState);
  const [district, setDistrict] = useState(defaultDistrict);
  const [market, setMarket] = useState("");
  const [commodity, setCommodity] = useState("");
  const [quantity, setQuantity] = useState("");
  const [unit, setUnit] = useState<YieldUnit>("quintals");
  const [costs, setCosts] = useState({ seeds: "", fertilizer: "", labor: "", irrigation: "", other: "" });
  const [priceMode, setPriceMode] = useState<PriceMode>("mandi");
  const [manualPrice, setManualPrice] = useState("");
  const [records, setRecords] = useState<Awaited<ReturnType<typeof fetchStoredPrices>>["records"]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [fetched, setFetched] = useState(false);
  const priceRequestId = useRef(0);

  useEffect(() => { setState(defaultState); setDistrict(defaultDistrict); }, [defaultRevision, defaultState, defaultDistrict]);

  const costValues = {
    seeds: parseAmount(costs.seeds),
    fertilizer: parseAmount(costs.fertilizer),
    labor: parseAmount(costs.labor),
    irrigation: parseAmount(costs.irrigation),
    other: parseAmount(costs.other),
  };
  const totalInvestment = costValues.seeds + costValues.fertilizer + costValues.labor + costValues.irrigation + costValues.other;
  const quintals = toQuintals(parseAmount(quantity), unit);
  const mandiEstimate = estimateYieldValue(records, parseAmount(quantity), unit);
  const manualPerQ = parseAmount(manualPrice);
  const manualGross = quintals > 0 && manualPerQ > 0 ? quintals * manualPerQ : null;

  const mandiPerQ = (() => {
    if (priceMode !== "mandi" || records.length === 0) return null;
    const nums = (key: "min_price_inr_per_quintal" | "max_price_inr_per_quintal" | "modal_price_inr_per_quintal") =>
      records.map((r) => Number(r[key])).filter((v) => Number.isFinite(v) && v >= 0);
    const mins = nums("min_price_inr_per_quintal");
    const maxs = nums("max_price_inr_per_quintal");
    const modals = nums("modal_price_inr_per_quintal");
    const avgPrices = modals.length ? modals : [...mins, ...maxs];
    if (!avgPrices.length) return null;
    return {
      min: Math.min(...(mins.length ? mins : avgPrices)),
      avg: avgPrices.reduce((s, v) => s + v, 0) / avgPrices.length,
      max: Math.max(...(maxs.length ? maxs : avgPrices)),
    };
  })();

  async function loadPrices(event?: FormEvent<HTMLFormElement>, auto = false) {
    event?.preventDefault();
    if (!auto) setPriceMode("mandi");
    if (!commodity.trim()) {
      priceRequestId.current += 1;
      setRecords([]);
      setFetched(false);
      setLoading(false);
      setError(auto ? "" : t.needCrop);
      return;
    }
    const requestId = ++priceRequestId.current;
    setLoading(true);
    setError("");
    setFetched(false);
    try {
      const params = buildPriceParams(state, district, commodity, market);
      const result = await fetchStoredPrices(params);
      if (requestId !== priceRequestId.current) return;
      setRecords(result.records);
      setFetched(true);
    } catch {
      if (requestId !== priceRequestId.current) return;
      setRecords([]);
      setFetched(true);
      setError(t.loadError);
    } finally {
      if (requestId === priceRequestId.current) setLoading(false);
    }
  }

  // Load mandi prices automatically only when a crop is selected in mandi mode.
  useEffect(() => {
    if (priceMode !== "mandi") return;
    if (!commodity.trim()) {
      priceRequestId.current += 1;
      setRecords([]);
      setFetched(false);
      setError("");
      setLoading(false);
      return;
    }
    priceRequestId.current += 1;
    setFetched(false);
    setRecords([]);
    setError("");
    const timer = window.setTimeout(() => { void loadPrices(undefined, true); }, 250);
    return () => { window.clearTimeout(timer); priceRequestId.current += 1; };
  }, [defaultRevision, priceMode, state, district, commodity, market, language]);

  const suggestionLabels = { recognized: t.recognized, suggested: t.suggested, notFound: t.notFound, unavailable: t.unavailable, showOptions: t.showOptions };
  const rows: Array<{ label: string; gross: number | null; perQ: number | null }> = priceMode === "mandi"
    ? [
        { label: t.min, gross: mandiEstimate?.minInr ?? null, perQ: mandiEstimate ? mandiEstimate.minInr / mandiEstimate.quintals : null },
        { label: t.avg, gross: mandiEstimate?.avgInr ?? null, perQ: mandiEstimate ? mandiEstimate.avgInr / mandiEstimate.quintals : null },
        { label: t.max, gross: mandiEstimate?.maxInr ?? null, perQ: mandiEstimate ? mandiEstimate.maxInr / mandiEstimate.quintals : null },
      ]
    : [{ label: t.priceUsed, gross: manualGross, perQ: manualPerQ > 0 ? manualPerQ : null }];

  const hasResult = priceMode === "mandi" ? !!mandiEstimate : manualGross !== null;
  const latestDate = records[0]?.arrival_date ?? null;
  const source = records[0]?.source ?? null;
  const basisLocation = [commodity.trim(), district.trim(), state.trim(), market.trim()].filter(Boolean).join(", ");
  const highlightRow = rows.find((row) => row.label === t.avg) ?? rows[0];
  const highlightNet = highlightRow && highlightRow.gross !== null ? highlightRow.gross - totalInvestment : null;
  const showResult = quintals > 0 && hasResult;
  let statusMessage = "";
  if (!showResult) {
    if (priceMode === "mandi") {
      if (error) statusMessage = "";
      else if (!commodity.trim()) statusMessage = t.needCrop;
      else if (loading) statusMessage = t.fetching;
      else if (!fetched) statusMessage = t.loadingRates;
      else if (!mandiPerQ) statusMessage = t.noPrices;
      else if (quintals <= 0) statusMessage = t.needQuantity;
    } else if (quintals <= 0) statusMessage = t.needQuantity;
    else if (manualPerQ <= 0) statusMessage = t.needManualPrice;
  }

  return (
    <section className="farmer-panel profit-panel" aria-labelledby="profit-title">
      <header className="farmer-heading market-hero">
        <p className="farmer-eyebrow">{t.eyebrow}</p>
        <h2 id="profit-title">{t.title}</h2>
        <p>{t.intro}</p>
      </header>

      <div className="profit-two-col">
        <form className="farmer-form profit-form" onSubmit={loadPrices} autoComplete="off">
          <div className="profit-form-col">
          <div className="profit-card" role="group" aria-labelledby="profit-card-location">
            <h3 className="profit-card-title" id="profit-card-location"><span className="profit-step">01</span>{t.location}</h3>
            <div className="farmer-grid profit-location-grid">
              <SuggestionInput field="state" label={t.state} placeholder={t.state} value={state} onChange={(v) => { setState(v); setDistrict(""); }} labels={suggestionLabels} />
              <SuggestionInput field="district" label={t.district} placeholder={t.district} value={district} state={state} onChange={setDistrict} labels={suggestionLabels} />
              <SuggestionInput field="commodity" label={priceMode === "mandi" ? t.cropRequired : t.crop} placeholder={t.cropPlaceholder} value={commodity} onChange={setCommodity} state={state} district={district} labels={suggestionLabels} />
              <label className="field">{t.mandi}<input autoComplete="off" value={market} placeholder={t.anyMandi} onChange={(e) => setMarket(e.target.value)} /></label>
            </div>
            <div className="profit-fetch-row">
              <button type="submit" className="search-button" disabled={loading}><span>{loading ? t.fetching : t.fetchPrices}</span>{!loading && <span className="button-arrow" aria-hidden="true">→</span>}</button>
            </div>
            {error && <p className="farmer-error" role="alert">{error}</p>}
            {fetched && !error && records.length === 0 && <p className="farmer-note">{t.noPrices}</p>}
            {fetched && records.length > 0 && <div className="mandi-data-summary profit-data-summary">
              <span><strong>{t.records}:</strong> {num(records.length, language)}</span>
              {latestDate && <span><strong>{t.latestDate}:</strong> {latestDate}</span>}
              {source && <span><strong>{t.source}:</strong> {source}</span>}
            </div>}
          </div>

          <div className="profit-card" role="group" aria-labelledby="profit-card-quantity">
            <h3 className="profit-card-title" id="profit-card-quantity"><span className="profit-step">02</span>{t.quantity}</h3>
            <div className="farmer-grid profit-quantity-grid">
              <label className="field">{t.quantity}<input autoComplete="off" type="number" min="0" step="any" inputMode="decimal" value={quantity} onKeyDown={blockNegativeKey} onChange={(e) => commitNonNegativeInput(e, setQuantity)} /></label>
              <label className="field">{t.unit}<select value={unit} onChange={(e) => setUnit(e.target.value as YieldUnit)}>
                <option value="quintals">{t.quintal}</option><option value="kg">{t.kg}</option><option value="tonnes">{t.tonne}</option>
              </select></label>
            </div>
          </div>
          </div>

          <div className="profit-form-col">
          <div className="profit-card" role="group" aria-labelledby="profit-card-costs">
            <h3 className="profit-card-title" id="profit-card-costs"><span className="profit-step">03</span>{t.costs}</h3>
            <div className="farmer-grid profit-cost-grid">
              {([["seeds", t.seeds], ["fertilizer", t.fertilizer], ["labor", t.labor], ["irrigation", t.irrigation], ["other", t.other]] as const).map(([key, label]) => (
                <label className="field" key={key}>{label} (₹)<input autoComplete="off" type="number" min="0" step="any" inputMode="decimal" placeholder="0" value={costs[key]} onKeyDown={blockNegativeKey} onChange={(e) => commitNonNegativeInput(e, (value) => setCosts((c) => ({ ...c, [key]: value })))} /></label>
              ))}
            </div>
            <div className="profit-total-row"><span>{t.totalInvestment}</span><strong>₹ {inr(totalInvestment, language)}</strong></div>
          </div>

          <div className="profit-card" role="group" aria-labelledby="profit-card-basis">
            <h3 className="profit-card-title" id="profit-card-basis"><span className="profit-step">04</span>{t.priceBasis}</h3>
            <div className="profit-mode-row">
              <label className={`profit-mode-option${priceMode === "mandi" ? " is-selected" : ""}`}>
                <input type="radio" name="priceMode" checked={priceMode === "mandi"} onChange={() => setPriceMode("mandi")} />
                <span className="profit-mode-copy"><strong>{t.useMandi}</strong><small>{t.useMandiHint}</small></span>
              </label>
              <label className={`profit-mode-option${priceMode === "manual" ? " is-selected" : ""}`}>
                <input type="radio" name="priceMode" checked={priceMode === "manual"} onChange={() => setPriceMode("manual")} />
                <span className="profit-mode-copy"><strong>{t.useManual}</strong><small>{t.useManualHint}</small></span>
              </label>
            </div>
            {priceMode === "mandi" && <p className="profit-inline-note">{t.autoRates}</p>}
            {priceMode === "manual" && <div className="farmer-grid profit-manual-price"><label className="field">{t.manualPrice}<input autoComplete="off" type="number" min="0" step="any" inputMode="decimal" value={manualPrice} onKeyDown={blockNegativeKey} onChange={(e) => commitNonNegativeInput(e, setManualPrice)} /></label></div>}
          </div>
          </div>
        </form>

        <section className="profit-results" aria-live="polite">
          <div className="profit-results-head">
            <span className="section-kicker">{t.basis}</span>
            <h3 className="profit-results-title">{t.results}</h3>
          </div>

          {priceMode === "mandi" && mandiPerQ && <>
            <div className="profit-basis-banner"><strong>{t.basis}:</strong> {t.basisMandi}{basisLocation ? ` — ${basisLocation}` : ""}</div>
            <div className="profit-summary-metrics profit-price-metrics">
              <article><small>{t.min} ({t.perQuintal})</small><strong>₹ {inr(mandiPerQ.min, language)}</strong></article>
              <article className="is-highlight"><small>{t.avg} ({t.perQuintal})</small><strong>₹ {inr(mandiPerQ.avg, language)}</strong></article>
              <article><small>{t.max} ({t.perQuintal})</small><strong>₹ {inr(mandiPerQ.max, language)}</strong></article>
            </div>
          </>}

          {statusMessage && <div className={`profit-status${priceMode === "mandi" && loading ? " is-loading" : ""}`}>
            {priceMode === "mandi" && loading && <span className="spinner" aria-hidden="true" />}
            <span>{statusMessage}</span>
          </div>}

          {showResult && <>
            {highlightNet !== null && highlightRow && <div className={`profit-outcome ${highlightNet >= 0 ? "is-profit" : "is-loss"}`}>
              <div>
                <small>{t.netReturn} · {highlightRow.label}</small>
                <strong>{highlightNet >= 0 ? "+" : "−"} ₹ {inr(Math.abs(highlightNet), language)}</strong>
              </div>
              <span className="profit-outcome-badge">{highlightNet >= 0 ? t.profit : t.loss}</span>
            </div>}

            <div className="profit-summary-metrics profit-info-metrics">
              <article><small>{t.totalInvestment}</small><strong>₹ {inr(totalInvestment, language)}</strong></article>
              <article><small>{t.quantity}</small><strong>{num(quintals, language)} {t.quintal.toLowerCase()}</strong></article>
              <article><small>{t.breakevenPrice}</small><strong>₹ {inr(totalInvestment / quintals, language)} <span className="profit-unit">/ {t.quintal.toLowerCase()}</span></strong></article>
            </div>

            <div className="table-scroll profit-table-wrap">
              <table className="profit-table">
                <thead><tr><th>{t.priceUsed}</th><th className="numeric">{t.perQuintal}</th><th className="numeric">{t.grossReturn}</th><th className="numeric">{t.netReturn}</th><th className="numeric">{t.breakevenQty}</th></tr></thead>
                <tbody>
                  {rows.map((row) => {
                    const gross = row.gross;
                    const net = gross === null ? null : gross - totalInvestment;
                    const beQty = row.perQ && row.perQ > 0 ? totalInvestment / row.perQ : null;
                    return (
                      <tr key={row.label}>
                        <td>{row.label}</td>
                        <td className="numeric">{row.perQ === null ? "—" : `₹ ${inr(row.perQ, language)}`}</td>
                        <td className="numeric">{gross === null ? "—" : `₹ ${inr(gross, language)}`}</td>
                        <td className={`numeric ${net !== null && net >= 0 ? "profit-positive" : net !== null ? "profit-negative" : ""}`}>{net === null ? "—" : <><span className="profit-tag">{net >= 0 ? t.profit : t.loss}</span> ₹ {inr(Math.abs(net), language)}</>}</td>
                        <td className="numeric">{beQty === null ? "—" : `${num(beQty, language)} ${t.quintal.toLowerCase()}`}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </>}

          <p className="profit-disclaimer">{t.note}</p>
        </section>
      </div>
    </section>
  );
}
