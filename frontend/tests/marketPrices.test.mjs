import assert from "node:assert/strict";
import test from "node:test";
import { buildPriceParams, estimateYieldValue, fetchStoredPrices, StoredPriceError } from "../src/marketPrices.ts";

const record = {
  arrival_date: "2026-12-21", state: "Rajasthan", district: "Jaipur",
  market: "Jaipur", commodity: "Wheat", variety: "Local", grade: "FAQ",
  min_price: "100.123", max_price: "200", modal_price: "150",
};

test("builds basic, individual and combined filters", () => {
  for (const [district, commodity] of [["", ""], [" Jaipur ", ""], ["", " Wheat "], ["Jaipur", "Wheat"]]) {
    const params = buildPriceParams("Rajasthan", district, commodity, "Chomu");
    assert.equal(params.get("state"), "Rajasthan");
    assert.equal(params.get("limit"), "50");
    assert.equal(params.get("offset"), "0");
    assert.equal(params.get("district"), district.trim() || null);
    assert.equal(params.get("commodity"), commodity.trim() || null);
    assert.equal(params.get("market"), "Chomu");
  }
});

test("requests only the SQLite endpoint and maps prices", async () => {
  const calls = [];
  const result = await fetchStoredPrices(buildPriceParams("Rajasthan", "Jaipur", "Wheat"), async (url) => {
    calls.push(url);
    return new Response(JSON.stringify({ records: [record], total: 1, limit: 50, offset: 0 }));
  });
  assert.equal(calls.length, 1);
  assert.equal(new URL(calls[0], "http://localhost").pathname, "/api/v1/mandi-prices");
  assert.equal(result.total, 1);
  assert.equal(result.records[0].min_price_inr_per_quintal, "100.123");
  assert.equal(result.records[0].modal_price_inr_per_quintal, "150");
});

test("handles empty pages and database errors", async () => {
  const params = buildPriceParams("Rajasthan", "", "");
  const empty = await fetchStoredPrices(params, async () =>
    new Response(JSON.stringify({ records: [], total: 0, limit: 50, offset: 0 })));
  assert.deepEqual(empty.records, []);
  await assert.rejects(fetchStoredPrices(params, async () => new Response("", { status: 503 })), StoredPriceError);
});

test("estimates min, average modal and max value for a harvest quantity", () => {
  const records = [
    { min_price_inr_per_quintal: "2000", modal_price_inr_per_quintal: "2200", max_price_inr_per_quintal: "2400" },
    { min_price_inr_per_quintal: "1800", modal_price_inr_per_quintal: "2000", max_price_inr_per_quintal: "2600" },
  ];
  const estimate = estimateYieldValue(records, 2, "tonnes");
  assert.equal(estimate.quintals, 20);
  assert.equal(estimate.minInr, 36000);
  assert.equal(estimate.maxInr, 52000);
  assert.equal(estimate.avgInr, 42000);
  assert.equal(estimateYieldValue(records, 0, "quintals"), null);
});
