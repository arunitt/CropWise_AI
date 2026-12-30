import assert from "node:assert/strict";
import test from "node:test";
import { setTimeout as wait } from "node:timers/promises";
import { suggestionParams, scheduleSuggestions } from "../src/mandiSuggestions.ts";
import { buildPriceParams } from "../src/marketPrices.ts";

test("includes only relevant parent selections", () => {
  const district = suggestionParams({ field: "district", query: "Jai", state: " Rajasthan ", district: "Old" });
  assert.equal(district.get("state"), "Rajasthan");
  assert.equal(district.has("district"), false);
  const crop = suggestionParams({ field: "commodity", query: "whe", state: "Punjab", district: "Ludhiana" });
  assert.equal(crop.get("state"), "Punjab");
  assert.equal(crop.get("district"), "Ludhiana");
  assert.equal(suggestionParams({ field: "state", query: "Raj", state: "Old" }).has("state"), false);
});

test("parent changes cancel pending suggestions and use the new context", async (t) => {
  const calls = [];
  t.mock.method(globalThis, "fetch", async (url, options) => {
    calls.push({ url, signal: options.signal });
    return new Response(JSON.stringify({
      field: "commodity", query: "whe", exact_match: false,
      status: "suggestions_available", suggestions: ["Wheat"],
    }));
  });
  const results = [];
  const old = scheduleSuggestions(
    { field: "commodity", query: "whe", state: "Rajasthan", district: "Jaipur" },
    (value) => results.push(value), () => assert.fail("Unexpected error"), 10,
  );
  old();
  const stop = scheduleSuggestions(
    { field: "commodity", query: "whe", state: "Punjab", district: "Ludhiana" },
    (value) => results.push(value), () => assert.fail("Unexpected error"), 10,
  );
  await wait(40);
  stop();
  assert.equal(calls.length, 1);
  const url = new URL(calls[0].url, "http://localhost");
  assert.equal(url.pathname, "/api/v1/mandi-suggestions");
  assert.equal(url.searchParams.get("state"), "Punjab");
  assert.equal(url.searchParams.get("district"), "Ludhiana");
  assert.equal(results[0].suggestions[0], "Wheat");
});

test("cancels an in-flight request and ignores its result", async (t) => {
  let signal;
  let finish;
  t.mock.method(globalThis, "fetch", (_url, options) => {
    signal = options.signal;
    return new Promise((resolve) => { finish = resolve; });
  });
  const stop = scheduleSuggestions(
    { field: "district", query: "Jai", state: "Rajasthan" },
    () => assert.fail("Stale result"), () => assert.fail("Stale error"), 0,
  );
  await wait(15);
  assert.ok(signal);
  stop();
  assert.equal(signal.aborted, true);
  finish(new Response(JSON.stringify({ suggestions: [] })));
  await wait(15);
});

test("unrecognized text remains usable for price search", () => {
  const params = buildPriceParams(" New State ", " Unknown District ", " New Crop ");
  assert.equal(params.get("state"), "New State");
  assert.equal(params.get("district"), "Unknown District");
  assert.equal(params.get("commodity"), "New Crop");
  assert.equal(buildPriceParams(" ", "", "").has("state"), false);
});
