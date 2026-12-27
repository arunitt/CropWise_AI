import assert from "node:assert/strict";
import test from "node:test";
import {
  buildBaseMLPayload,
  calculateElapsedDays,
  computeTotalProduction,
  emptyFarmMLDraft,
  getSupportedCropsFor,
} from "../src/mlApi.ts";

const sampleCatalogue = {
  crops: [
    { crop_id: "wheat", crop_name: "Wheat", name_hi: "गेहूँ", crop_category: "cereals_millets", cycle_type: "annual", duration_days_min: 115, duration_days_max: 145, duration_days_avg: 130, valid_seasons: ["Rabi"] },
    { crop_id: "apple", crop_name: "Apple", name_hi: "सेब", crop_category: "fruits", cycle_type: "perennial", duration_days_min: 160, duration_days_max: 200, duration_days_avg: 180, valid_seasons: ["Perennial"] },
  ],
  states: [],
  seasons: ["Kharif", "Rabi", "Zaid", "Perennial"],
  valid_combinations: [
    { crop_id: "wheat", state: "Rajasthan", season: "Rabi" },
    { crop_id: "apple", state: "Himachal Pradesh", season: "Perennial" },
  ],
  counts: { crops: 2, states_uts: 2, districts: 2, valid_combinations: 2 },
  disclaimer: "synthetic",
};

test("buildBaseMLPayload excludes EC and land_area_unit while preserving optional land_area", () => {
  const draft = { ...emptyFarmMLDraft("Rajasthan", "Jaipur"), season: "Rabi", land_area: "2.5", soil_ph: "7.2" };
  const payload = buildBaseMLPayload(draft);
  assert.equal(payload.land_area, 2.5);
  assert.equal(payload.soil_ph, 7.2);
  assert.equal(payload.nitrogen_kg_ha, null);
  assert.equal("electrical_conductivity" in payload, false);
  assert.equal("land_area_unit" in payload, false);
});

test("getSupportedCropsFor filters strictly by state and season", () => {
  assert.deepEqual(
    getSupportedCropsFor(sampleCatalogue, "Rajasthan", "Rabi").map((c) => c.crop_id),
    ["wheat"],
  );
  assert.deepEqual(
    getSupportedCropsFor(sampleCatalogue, "Kerala", "Rabi"),
    [],
  );
});

test("calculateElapsedDays computes days and flags future dates negative", () => {
  assert.equal(calculateElapsedDays("2026-11-01", "2026-12-01"), 30);
  assert.equal(calculateElapsedDays("2026-12-10", "2026-12-01"), -9);
  assert.equal(calculateElapsedDays("", "2026-12-01"), null);
});

test("computeTotalProduction returns yield * area only when both are valid", () => {
  assert.equal(computeTotalProduction(3.2, "2.5"), 8);
  assert.equal(computeTotalProduction(null, "2.5"), null);
  assert.equal(computeTotalProduction(3.2, ""), null);
  assert.equal(computeTotalProduction(3.2, "0"), null);
});
