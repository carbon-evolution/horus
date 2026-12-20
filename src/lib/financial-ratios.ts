import type { FinancialSeriesPoint } from "./types";

// Figures for the Financials page. A filing can miss any item except revenue;
// what depends on a missing one is null (shown as "—"), never 0.
const share = (part: number | null, revenue: number) => (part == null || !revenue ? null : (part / revenue) * 100);

export function keyRatios(rows: FinancialSeriesPoint[]) {
  return rows.map((r) => ({
    company: r.company,
    revenue: r.revenue,
    profit: r.profit,
    margin: share(r.profit, r.revenue),
    rndPct: share(r.rnd, r.revenue),
    capex: r.capex,
  }));
}

/** Sum of one item, and its share of the revenue of the companies that report it. */
function total(rows: FinancialSeriesPoint[], key: "profit" | "rnd") {
  const reported = rows.filter((r) => r[key] != null);
  const sum = reported.length ? reported.reduce((n, r) => n + (r[key] ?? 0), 0) : null;
  return { sum, pct: share(sum, reported.reduce((n, r) => n + r.revenue, 0)) };
}

export function financialTotals(rows: FinancialSeriesPoint[]) {
  const profit = total(rows, "profit");
  return {
    revenue: rows.reduce((n, r) => n + r.revenue, 0),
    profit: profit.sum,
    margin: profit.pct,
    rndPct: total(rows, "rnd").pct,
    withoutProfit: rows.filter((r) => r.profit == null).map((r) => r.company),
  };
}
