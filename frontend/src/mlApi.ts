export type Season = "Kharif" | "Rabi" | "Zaid" | "Perennial";
export type PredictionStage = "before_sowing" | "during_growth";

export interface MLCropItem {
  crop_id: string;
  crop_name: string;
  name_hi: string;
  crop_category: string;
  cycle_type: string;
  duration_days_min: number;
  duration_days_max: number;
  duration_days_avg: number;
  valid_seasons: Season[];
}

export interface MLDistrictItem {
  name: string;
  latitude: number;
  longitude: number;
}

export interface MLStateItem {
  state: string;
  iso_code: string;
  region_group: string;
  agro_climatic_zone: string;
  districts: MLDistrictItem[];
}

export interface MLCatalogue {
  crops: MLCropItem[];
  states: MLStateItem[];
  seasons: Season[];
  valid_combinations: Array<{ crop_id: string; state: string; season: Season }>;
  counts: {
    crops: number;
    states_uts: number;
    districts: number;
    valid_combinations: number;
  };
  disclaimer: string;
}

export interface FarmMLDraft {
  state: string;
  district: string;
  season: Season | "";
  land_area: string;
  soil_type: string;
  regional_soil_group: string;
  soil_ph: string;
  nitrogen_kg_ha: string;
  phosphorus_kg_ha: string;
  potassium_kg_ha: string;
  organic_carbon_pct: string;
  irrigation_availability: "" | "none" | "limited" | "adequate";
  irrigation_type: string;
  fertilizer_type: string;
  fertilizer_quantity: string;
  fertilizer_unit: string;
  organic_manure_usage: string;
  manure_quantity: string;
  manure_unit: string;
  farming_method: string;
  land_preparation_method: string;
  previous_crop: string;
  previous_season: string;
  sowing_date: string;
}

export interface EvaluatePrefill {
  cropId: string;
  draft: FarmMLDraft;
  revision: number;
}

export interface FactorItem {
  factor: string;
  effect: number;
}

export interface MissingHintItem {
  input: string;
  message: string;
}

export interface ProvenanceSummary {
  farmer_provided: string[];
  external: string[];
  derived: string[];
  missing?: string[];
  missing_optional?: string[];
}

export interface RecommendationItem {
  crop_id: string;
  crop_name: string;
  name_hi: string;
  crop_category: string;
  cycle_type: string;
  rank: number;
  is_tied: boolean;
  productive_harvest_likelihood: number;
  productive_harvest_likelihood_pct: number;
  label: string;
  top_positive_factors: FactorItem[];
  top_negative_factors: FactorItem[];
  missing_optional_inputs: MissingHintItem[];
}

export interface CropRecommendationsResponse {
  status: "ok" | "no_supported_crops";
  model_used: string;
  model_algorithm?: string;
  state: string;
  district: string;
  agro_climatic_zone?: string;
  season: Season;
  total_supported_crops: number;
  recommendations: RecommendationItem[];
  provenance?: ProvenanceSummary;
  disclaimer: string;
  message?: string;
}

export interface Phase2EvaluationResult {
  status: "available" | "unavailable";
  model_used?: string;
  model_algorithm?: string;
  label?: string;
  productive_harvest_likelihood?: number;
  productive_harvest_likelihood_pct?: number;
  top_positive_factors?: FactorItem[];
  top_negative_factors?: FactorItem[];
  missing_optional_inputs?: MissingHintItem[];
  reason_code?: string;
  message?: string;
  disclaimer?: string;
}

export interface Phase3YieldResult {
  status: "available" | "unavailable";
  model_used?: string;
  model_algorithm?: string;
  prediction_stage: PredictionStage;
  estimated_yield_t_ha: number | null;
  unit?: string;
  elapsed_growing_days?: number | null;
  crop_duration_days_avg?: number;
  observation_progress_frac?: number;
  weather_data_source?: string;
  land_area_ha?: number | null;
  estimated_total_production_tonnes: number | null;
  total_production_note?: string | null;
  reason_code?: string;
  message?: string;
  disclaimer?: string;
}

export interface CropEvaluationResponse {
  crop: MLCropItem;
  location: {
    state: string;
    district: string;
    agro_climatic_zone: string;
    season: Season;
  };
  prediction_stage: PredictionStage;
  phase2_success: Phase2EvaluationResult;
  phase3_yield: Phase3YieldResult;
  provenance: ProvenanceSummary;
  disclaimer: string;
}

export class MLApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.status = status;
  }
}

export function emptyFarmMLDraft(defaultState = "", defaultDistrict = ""): FarmMLDraft {
  return {
    state: defaultState,
    district: defaultDistrict,
    season: "",
    land_area: "",
    soil_type: "",
    regional_soil_group: "",
    soil_ph: "",
    nitrogen_kg_ha: "",
    phosphorus_kg_ha: "",
    potassium_kg_ha: "",
    organic_carbon_pct: "",
    irrigation_availability: "",
    irrigation_type: "",
    fertilizer_type: "",
    fertilizer_quantity: "",
    fertilizer_unit: "kg/ha",
    organic_manure_usage: "",
    manure_quantity: "",
    manure_unit: "kg/ha",
    farming_method: "",
    land_preparation_method: "",
    previous_crop: "",
    previous_season: "",
    sowing_date: "",
  };
}

function optionalNum(raw: string): number | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const parsed = Number(trimmed);
  return Number.isFinite(parsed) ? parsed : null;
}

export function buildBaseMLPayload(draft: FarmMLDraft): Record<string, unknown> {
  return {
    state: draft.state.trim(),
    district: draft.district.trim(),
    season: draft.season,
    land_area: optionalNum(draft.land_area),
    soil_type: draft.soil_type.trim(),
    regional_soil_group: draft.regional_soil_group.trim(),
    soil_ph: optionalNum(draft.soil_ph),
    nitrogen_kg_ha: optionalNum(draft.nitrogen_kg_ha),
    phosphorus_kg_ha: optionalNum(draft.phosphorus_kg_ha),
    potassium_kg_ha: optionalNum(draft.potassium_kg_ha),
    organic_carbon_pct: optionalNum(draft.organic_carbon_pct),
    irrigation_availability: draft.irrigation_availability,
    irrigation_source: draft.irrigation_type,
    irrigation_type: draft.irrigation_type,
    fertilizer_type: draft.fertilizer_type,
    fertilizer_quantity: optionalNum(draft.fertilizer_quantity),
    fertilizer_unit: draft.fertilizer_unit || "kg/ha",
    organic_manure_usage: draft.organic_manure_usage,
    manure_quantity: optionalNum(draft.manure_quantity),
    manure_unit: draft.manure_unit || "kg/ha",
    farming_method: draft.farming_method,
    land_preparation_method: draft.land_preparation_method,
    previous_crop: draft.previous_crop.trim(),
    previous_season: draft.previous_season,
    sowing_date: draft.sowing_date.trim() || null,
  };
}

async function readErrorDetail(response: Response, fallback: string): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: string };
    if (typeof body?.detail === "string" && body.detail.trim()) return body.detail;
  } catch { /* ignore JSON parse failures */ }
  return fallback;
}

export async function fetchMLCatalogue(signal?: AbortSignal): Promise<MLCatalogue> {
  const response = await fetch("/api/v1/ml/catalogue", { signal });
  if (!response.ok) {
    throw new MLApiError(await readErrorDetail(response, "ML catalogue is unavailable."), response.status);
  }
  return (await response.json()) as MLCatalogue;
}

export async function fetchCropRecommendations(
  draft: FarmMLDraft,
  signal?: AbortSignal,
): Promise<CropRecommendationsResponse> {
  const response = await fetch("/api/v1/crop-recommendations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(buildBaseMLPayload(draft)),
    signal,
  });
  if (!response.ok) {
    throw new MLApiError(await readErrorDetail(response, "Crop recommendations could not be generated."), response.status);
  }
  return (await response.json()) as CropRecommendationsResponse;
}

export async function fetchCropEvaluation(
  cropId: string,
  predictionStage: PredictionStage,
  draft: FarmMLDraft,
  signal?: AbortSignal,
): Promise<CropEvaluationResponse> {
  const response = await fetch("/api/v1/crop-evaluations", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      ...buildBaseMLPayload(draft),
      crop_id: cropId,
      prediction_stage: predictionStage,
    }),
    signal,
  });
  if (!response.ok) {
    throw new MLApiError(await readErrorDetail(response, "Crop evaluation could not be completed."), response.status);
  }
  return (await response.json()) as CropEvaluationResponse;
}

export function getSupportedCropsFor(catalogue: MLCatalogue | null, state: string, season: string): MLCropItem[] {
  if (!catalogue || !state || !season) return [];
  const allowedIds = new Set(
    catalogue.valid_combinations
      .filter((c) => c.state.toLowerCase() === state.toLowerCase() && c.season === season)
      .map((c) => c.crop_id),
  );
  return catalogue.crops.filter((crop) => allowedIds.has(crop.crop_id));
}

export function calculateElapsedDays(sowingDateIso: string, todayIso = new Date().toISOString().slice(0, 10)): number | null {
  if (!sowingDateIso) return null;
  const s = new Date(`${sowingDateIso}T00:00:00Z`).getTime();
  const t = new Date(`${todayIso}T00:00:00Z`).getTime();
  if (!Number.isFinite(s) || !Number.isFinite(t)) return null;
  return Math.round((t - s) / 86400000);
}

export function computeTotalProduction(yieldTHa: number | null, landAreaRaw: string): number | null {
  if (yieldTHa === null || !Number.isFinite(yieldTHa) || yieldTHa < 0) return null;
  const area = optionalNum(landAreaRaw);
  if (area === null || area <= 0) return null;
  return Math.round(yieldTHa * area * 1000) / 1000;
}
