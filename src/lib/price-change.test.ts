// What a price change looks like when there is none to show (#134).
import { test } from "node:test";
import assert from "node:assert/strict";
import { priceChange } from "./price-change";

test("a listed company without a price history shows a dash, not Private or 0%", () => {
  assert.deepEqual(priceChange("NVDA", null), { text: "—", color: "var(--text-faint)" });
});

test("a private company is labelled Private", () => {
  assert.equal(priceChange("Private", 0).text, "Private");
  assert.equal(priceChange("Private", null).text, "Private");
});

test("a real zero is a figure", () => {
  assert.deepEqual(priceChange("NVDA", 0), { text: "0.0%", color: "var(--text-dim)" });
});

test("gains and losses keep their sign, colour and precision", () => {
  assert.deepEqual(priceChange("NVDA", 2.5, 2), { text: "+2.50%", color: "var(--pos)" });
  assert.deepEqual(priceChange("NVDA", -24.93), { text: "-24.9%", color: "var(--neg)" });
});

test("a change too small to show is not given a sign", () => {
  assert.equal(priceChange("NVDA", -0.01).text, "0.0%");
});
