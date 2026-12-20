// The Financials page with figures missing from a filing (#137).
import { test } from "node:test";
import assert from "node:assert/strict";
import type { FinancialSeriesPoint } from "./types";
import { financialTotals, keyRatios } from "./financial-ratios";

const row = (company: string, revenue: number, profit: number | null, rnd: number | null = null): FinancialSeriesPoint =>
  ({ company, revenue, profit, rnd, capex: null });

test("a missing profit gives no margin, not 0%", () => {
  const [broadcom] = keyRatios([row("Broadcom", 106.5, null, 11.8)]);
  assert.equal(broadcom.profit, null);
  assert.equal(broadcom.margin, null);
  assert.equal(broadcom.rndPct?.toFixed(1), "11.1");
});

test("totals leave out companies without the figure, on both sides of the margin", () => {
  const t = financialTotals([row("A", 100, 20, 10), row("Broadcom", 900, null), row("B", 100, -10)]);
  assert.deepEqual(t, { revenue: 1100, profit: 10, margin: 5, rndPct: 10, withoutProfit: ["Broadcom"] });
});

test("no figures at all is no value", () => {
  assert.deepEqual(financialTotals([]), { revenue: 0, profit: null, margin: null, rndPct: null, withoutProfit: [] });
  assert.equal(keyRatios([row("A", 0, 1)])[0].margin, null);
});
