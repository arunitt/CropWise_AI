export interface MarketPrice {
  arrival_date: string | null;
  state: string | null;
  district: string | null;
  market: string | null;
  commodity: string | null;
  variety: string | null;
  grade: string | null;
  min_price_inr_per_quintal: string | number | null;
  max_price_inr_per_quintal: string | number | null;
  modal_price_inr_per_quintal: string | number | null;
  source?: string | null;
  needs_review?: boolean;
}

export interface PriceResults {
  records: MarketPrice[];
  total: number;
  fetchedAt?: string;
}

interface StoredPricePage {
  records: Array<{
    arrival_date: string;
    state: string;
    district: string;
    market: string;
    commodity: string;
    variety: string;
    grade: string;
    min_price: string;
    max_price: string;
    modal_price: string;
    source?: string;
    needs_review?: boolean;
  }>;
  total: number;
  limit: number;
  offset: number;
}

export class StoredPriceError extends Error {}

export type YieldUnit = "quintals" | "kg" | "tonnes";

export interface YieldValueEstimate {
  quintals: number;
  sampleSize: number;
  minInr: number;
  avgInr: number;
  maxInr: number;
}

function numbers(records: MarketPrice[], key: keyof MarketPrice): number[] {
  return records.map((record) => Number(record[key])).filter((value) => Number.isFinite(value) && value >= 0);
}

export function toQuintals(amount: number, unit: YieldUnit): number {
  if (!Number.isFinite(amount) || amount <= 0) return 0;
  if (unit === "kg") return amount / 100;
  if (unit === "tonnes") return amount * 10;
  return amount;
}

export function estimateYieldValue(records: MarketPrice[], amount: number, unit: YieldUnit): YieldValueEstimate | null {
  const quintals = toQuintals(amount, unit);
  if (quintals <= 0) return null;
  const mins = numbers(records, "min_price_inr_per_quintal");
  const maxs = numbers(records, "max_price_inr_per_quintal");
  const modals = numbers(records, "modal_price_inr_per_quintal");
  const avgPrices = modals.length ? modals : [...mins, ...maxs];
  if (!avgPrices.length) return null;
  const avgPrice = avgPrices.reduce((sum, value) => sum + value, 0) / avgPrices.length;
  const minPrice = Math.min(...(mins.length ? mins : avgPrices));
  const maxPrice = Math.max(...(maxs.length ? maxs : avgPrices));
  return {
    quintals,
    sampleSize: records.length,
    minInr: quintals * minPrice,
    avgInr: quintals * avgPrice,
    maxInr: quintals * maxPrice,
  };
}

export function buildPriceParams(state: string, district: string, commodity: string, market = ""): URLSearchParams {
  const params = new URLSearchParams({ limit: "50", offset: "0" });
  if (state.trim()) params.set("state", state.trim());
  if (district.trim()) params.set("district", district.trim());
  if (commodity.trim()) params.set("commodity", commodity.trim());
  if (market.trim()) params.set("market", market.trim());
  return params;
}

export async function fetchStoredPrices(
  params: URLSearchParams,
  request: typeof fetch = fetch,
): Promise<PriceResults> {
  const response = await request(`/api/v1/mandi-prices?${params.toString()}`);
  if (!response.ok) throw new StoredPriceError("Stored prices could not be loaded");
  const page = (await response.json()) as StoredPricePage;
  return {
    total: page.total,
    records: page.records.map((record) => ({
      arrival_date: record.arrival_date,
      state: record.state,
      district: record.district,
      market: record.market,
      commodity: record.commodity,
      variety: record.variety,
      grade: record.grade,
      min_price_inr_per_quintal: record.min_price,
      max_price_inr_per_quintal: record.max_price,
      modal_price_inr_per_quintal: record.modal_price,
      source: record.source,
      needs_review: record.needs_review,
    })),
  };
}

export interface AllStoredPricesResult {
  records: MarketPrice[];
  total: number;
  pages: number;
  truncated: boolean;
}

/** Fetch every stored page for the given filters so comparisons cover all mandis. */
export async function fetchAllStoredPrices(
  params: URLSearchParams,
  request: typeof fetch = fetch,
  maxRecords = 3000,
): Promise<AllStoredPricesResult> {
  const records: MarketPrice[] = [];
  let offset = 0;
  let total = 0;
  let pages = 0;
  let truncated = false;
  while (true) {
    const pageParams = new URLSearchParams(params);
    pageParams.set("limit", "100");
    pageParams.set("offset", String(offset));
    const page = await fetchStoredPrices(pageParams, request);
    total = page.total;
    pages += 1;
    records.push(...page.records);
    offset += page.records.length;
    if (page.records.length === 0 || records.length >= total) break;
    if (records.length >= maxRecords) { truncated = true; break; }
  }
  return { records, total, pages, truncated };
}
