// Data accessors in provider.ts over an in-memory Postgres + Redis (no services).
// provider.ts and db.ts import "server-only"; `npm test` runs with
// --conditions=react-server so that import resolves to its empty server build.
// db.ts takes its clients from globalThis (the dev-HMR singletons), so the fakes
// are installed there before the first read.
import { test, beforeEach } from "node:test";
import assert from "node:assert/strict";
import type { Company, FinancialSeriesPoint, SupplierEdge } from "./types";
// Static import is fine: db.ts looks the clients up on first read, not at import.
import * as P from "./provider";

const rows = new Map<string, unknown>(); // "industry/dataset" -> payload (Postgres)
const cache = new Map<string, string>(); // Redis
let sqlReads = 0;
const g = globalThis as Record<string, unknown>;
g._redis = {
  async get(k: string) { return cache.get(k) ?? null; },
  async set(k: string, v: string) { cache.set(k, v); return "OK"; },
};
g._pgPool = {
  async query(_text: string, params: [string, string]) {
    sqlReads++;
    const key = `${params[0]}/${params[1]}`;
    return rows.has(key) ? { rowCount: 1, rows: [{ payload: rows.get(key) }] } : { rowCount: 0, rows: [] };
  },
};


const company = (id: string, name: string, changeYtd = 1): Company =>
  ({ id, name, ticker: id.toUpperCase(), marketCap: "$1B", price: "1", change24h: 0, changeYtd });
const edge = (supplier: string, buyer: string, material: string, spend: string): SupplierEdge =>
  ({ supplier, buyer, material, spend, tier: 1, risk: "medium" });

beforeEach(() => { rows.clear(); cache.clear(); sqlReads = 0; });

test("list accessors return the stored payload, or their empty fallback", async () => {
  rows.set("ai/companies", [company("openai", "OpenAI")]);
  assert.deepEqual((await P.getCompanies("ai")).map((c) => c.id), ["openai"]);
  assert.deepEqual(await P.getNews("ai"), []);
  assert.deepEqual(await P.getSankey("ai"), { nodes: [], links: [] });
  assert.deepEqual(await P.getMarketIntel("battery"), { inventoryRatio: [], leadTimes: [], utilization: [] });
  assert.equal(await P.getCompareRadar("ai"), null);
  // a Postgres hit is cached, so the second read does not query again
  await P.getCompanies("ai");
  assert.equal(sqlReads, 1 + 4);
  assert.ok(cache.has("scr:ai:companies"));
});

test("global datasets are read from the _global partition", async () => {
  rows.set("_global/chokepoints", [{ name: "Suez Canal", share: "12%", risk: "medium" }]);
  rows.set("_global/sources", [{ name: "SEC EDGAR" }]);
  assert.equal((await P.getChokepoints())[0].name, "Suez Canal");
  assert.equal((await P.getDataSources())[0].name, "SEC EDGAR");
});

test("per-company maps return the entry, or null / [] when the company is absent", async () => {
  rows.set("semiconductor/holdings", { tsmc: { parent: null, subsidiaries: ["TSMC Arizona"], investments: [] } });
  rows.set("semiconductor/filings", { tsmc: [{ form: "6-K", date: "2026-11-01", label: "x", href: "https://www.sec.gov/x" }] });
  rows.set("semiconductor/risks", { tsmc: [{ id: "r1" }], intel: [] });
  rows.set("semiconductor/companySummary", { tsmc: "Foundry leader." });
  assert.deepEqual((await P.getHoldings("semiconductor", "tsmc"))?.subsidiaries, ["TSMC Arizona"]);
  assert.equal(await P.getHoldings("semiconductor", "nvidia"), null);
  assert.equal((await P.getFilings("semiconductor", "tsmc")).length, 1);
  assert.deepEqual(await P.getFilings("semiconductor", "nvidia"), []);
  assert.equal((await P.getRisks("semiconductor", "tsmc")).length, 1);
  assert.deepEqual(Object.keys(await P.getAllRisks("semiconductor")), ["tsmc", "intel"]);
  assert.equal(await P.getCompanySummary("semiconductor", "tsmc"), "Foundry leader.");
  assert.equal(await P.getScores("semiconductor", "tsmc"), null);
  assert.equal(await P.getCyber("semiconductor", "tsmc"), null);
  assert.equal(await P.getFinancialHistory("semiconductor", "tsmc"), null);
});

test("findCompanyHome locates the industry that tracks a company id", async () => {
  rows.set("semiconductor/companies", [company("tsmc", "TSMC")]);
  rows.set("battery/companies", [company("catl", "CATL")]);
  assert.equal((await P.findCompanyHome("catl"))?.industry, "battery");
  assert.equal((await P.findCompanyHome("tsmc"))?.company.name, "TSMC");
  assert.equal(await P.findCompanyHome("nope"), null);
  assert.equal(await P.getCompany("semiconductor", "catl"), undefined);
});

test("getCompanyMeta prefers stored metadata and otherwise derives a stable default", async () => {
  rows.set("ai/companyMeta", { openai: { ceo: "Sam Altman" } });
  rows.set("ai/companies", [company("anthropic", "Anthropic", 12), company("meta", "Meta", -3)]);
  assert.equal((await P.getCompanyMeta("ai", "openai")).ceo, "Sam Altman");

  const a = await P.getCompanyMeta("ai", "anthropic");
  assert.deepEqual(await P.getCompanyMeta("ai", "anthropic"), a, "deterministic");
  assert.equal(a.description, "Anthropic is a tracked ai company.");
  assert.ok(["low", "medium", "high"].includes(a.exposure));
  assert.equal(a.segments.reduce((s, x) => s + x.share, 0), 100);
  assert.match(a.employees, /^\d+k$/);
  const founded = Number(a.founded);
  assert.ok(founded >= 1970 && founded < 2015);
  // positive YTD adds 20 to the health score, negative adds 5; both stay in 0-100
  for (const id of ["anthropic", "meta", "unknown-id"]) {
    const m = await P.getCompanyMeta("ai", id);
    assert.ok(m.healthScore >= 55 && m.healthScore <= 89, `${id}: ${m.healthScore}`);
  }
  assert.equal((await P.getCompanyMeta("ai", "unknown-id")).description, "unknown-id is a tracked ai company.");
});

test("getFinancialsTTM uses the real series when present, else ramps the snapshot", async () => {
  rows.set("ai/financialsTTM", { openai: [{ period: "Q1'26", revenue: 9, profit: 1, rnd: 2, capex: 3 }] });
  assert.equal((await P.getFinancialsTTM("ai", "openai"))[0].period, "Q1'26");

  rows.set("ai/companies", [company("meta", "Meta")]);
  rows.set("ai/financials", [{ company: "META", revenue: 100, profit: 40, rnd: 30, capex: 20 } satisfies FinancialSeriesPoint]);
  const ttm = await P.getFinancialsTTM("ai", "meta");
  assert.equal(ttm.length, 6);
  assert.equal(ttm[0].revenue, 82); // 0.82 x snapshot
  assert.equal(ttm[5].revenue, 100); // ends at the snapshot
  for (let i = 1; i < ttm.length; i++) assert.ok(ttm[i].revenue > ttm[i - 1].revenue);
  assert.deepEqual(await P.getFinancialsTTM("ai", "no-snapshot"), []);
});

test("getSupplyGraph builds nodes once per name, weights them by spend, links supplier -> buyer", async () => {
  rows.set("semiconductor/companies", [company("nvidia", "NVIDIA"), company("tsmc", "TSMC")]);
  rows.set("semiconductor/supplierEdges", [
    edge("TSMC", "NVIDIA", "CoWoS", "$12.5B"),
    edge("SK hynix", "NVIDIA", "HBM", "$8B"),
    edge("ASML", "TSMC", "EUV", "n/a"), // unparseable spend counts as 1
  ]);
  const { nodes, links } = await P.getSupplyGraph("semiconductor");
  const byId = Object.fromEntries(nodes.map((n) => [n.id, n]));
  assert.equal(nodes.length, 4);
  assert.equal(byId["NVIDIA"].group, "company");
  assert.equal(byId["SK hynix"].group, "supplier");
  assert.equal(byId["NVIDIA"].val, 1 + 12.5 + 8);
  assert.equal(byId["TSMC"].val, 1 + 12.5 + 1);
  assert.deepEqual(links.map((l) => [l.source, l.target, l.value]), [["TSMC", "NVIDIA", 12.5], ["SK hynix", "NVIDIA", 8], ["ASML", "TSMC", 1]]);
});

test("getSupplierMaterialSankey keeps supplier and buyer columns distinct", async () => {
  rows.set("ai/supplierEdges", [edge("TSMC", "NVIDIA", "CoWoS", "$10B"), edge("NVIDIA", "TSMC", "GPUs", "$2B")]);
  const s = await P.getSupplierMaterialSankey("ai");
  assert.equal(s.unit, "$B/yr");
  const names = s.nodes.map((n) => n.name);
  assert.deepEqual(names, ["TSMC", "CoWoS", "NVIDIA ", "NVIDIA", "GPUs", "TSMC "]);
  assert.equal(new Set(names).size, names.length);
  for (const l of s.links) assert.ok(l.source < names.length && l.target < names.length && l.value > 0);
  assert.equal(s.links.length, 4);
});

test("getIndustryBundle gathers every dashboard dataset for one industry", async () => {
  rows.set("battery/kpis", [{ label: "x", value: "1", icon: "Box", accent: "#000" }]);
  rows.set("battery/radar", [{ axis: "Geopolitical Risk", value: 40 }]);
  const b = await P.getIndustryBundle("battery");
  assert.deepEqual(Object.keys(b).sort(), ["companies", "deals", "facilities", "financials", "kpis", "news", "radar", "research", "sankey", "suppliers"]);
  assert.equal(b.kpis.length, 1);
  assert.equal(b.radar[0].value, 40);
});
