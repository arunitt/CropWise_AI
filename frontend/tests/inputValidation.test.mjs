import assert from "node:assert/strict";
import test from "node:test";
import { blockNegativeKey, commitNonNegativeInput, isNegativeNumberKey, isPositiveNumberValue, nonNegativeInputValue } from "../src/inputValidation.ts";

test("accepts empty, zero and positive numeric input values", () => {
  assert.equal(nonNegativeInputValue(""), "");
  assert.equal(nonNegativeInputValue("0"), "0");
  assert.equal(nonNegativeInputValue("0.5"), "0.5");
  assert.equal(nonNegativeInputValue("42"), "42");
});

test("rejects negative and non-numeric input values", () => {
  assert.equal(nonNegativeInputValue("-0.1"), null);
  assert.equal(nonNegativeInputValue("-5"), null);
  assert.equal(nonNegativeInputValue("abc"), null);
  assert.equal(nonNegativeInputValue("Infinity"), null);
});

test("requires land area values to be strictly positive", () => {
  assert.equal(isPositiveNumberValue(""), false);
  assert.equal(isPositiveNumberValue("0"), false);
  assert.equal(isPositiveNumberValue("-1"), false);
  assert.equal(isPositiveNumberValue("0.01"), true);
  assert.equal(isPositiveNumberValue("2.5"), true);
});

test("identifies keys that start negative numbers", () => {
  assert.equal(isNegativeNumberKey("-"), true);
  assert.equal(isNegativeNumberKey("Minus"), true);
  assert.equal(isNegativeNumberKey("Subtract"), true);
  assert.equal(isNegativeNumberKey("5"), false);
});

test("blocks minus keydown and ignores negative change events", () => {
  let prevented = false;
  blockNegativeKey({ key: "-", preventDefault: () => { prevented = true; } });
  assert.equal(prevented, true);

  const committed = [];
  commitNonNegativeInput({ target: { value: "-5" } }, (value) => committed.push(value));
  commitNonNegativeInput({ target: { value: "0" } }, (value) => committed.push(value));
  commitNonNegativeInput({ target: { value: "1.5" } }, (value) => committed.push(value));
  assert.deepEqual(committed, ["0", "1.5"]);
});
