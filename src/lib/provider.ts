import "server-only";
import { readDataset } from "@/lib/db";
import { INDUSTRIES } from "@/lib/types";
import type {
  FilingRelationship,
  Industry, Company, CompanyMeta, FinancialTTMPoint, FinancialSeriesPoint,
  PatentRow, Facility, NewsItem, Deal, Supplier, ResearchRow, RadarAxis,
  SankeyData, Kpi, SupplierEdge, SupplierProfile, RawMaterial, TradeShipment, GraphData,
  GraphNode, GraphLink, Policy, EsgProfile, GeoRisk, Chokepoint, MarketIntel,
  SourceInfo, AlertItem, IndustryData, Holdings, Filing, FinancialHistory,
  Scores, Risk, Cyber,
} from "@/lib/types";

const ds = <T>(industry: string, name: string, fallback: T) => readDataset<T>(industry, name, fallback);

// --- Base datasets ---
export const getKpis = (i: Industry) => ds<Kpi[]>(i, "kpis", []);
export const getCompanies = (i: Industry) => ds<Company[]>(i, "companies", []);
export const getFacilities = (i: Industry) => ds<Facility[]>(i, "facilities", []);
export const getNews = (i: Industry) => ds<NewsItem[]>(i, "news", []);
export const getDeals = (i: Industry) => ds<Deal[]>(i, "deals", []);
export const getSuppliers = (i: Industry) => ds<Supplier[]>(i, "suppliers", []);
export const getResearch = (i: Industry) => ds<ResearchRow[]>(i, "research", []);
export const getRadar = (i: Industry) => ds<RadarAxis[]>(i, "radar", []);
export const getSankey = (i: Industry) => ds<SankeyData>(i, "sankey", { nodes: [], links: [] });
export const getFinancialsSnapshot = (i: Industry) => ds<FinancialSeriesPoint[]>(i, "financials", []);
export const getSupplierEdges = (i: Industry) => ds<SupplierEdge[]>(i, "supplierEdges", []);
export const getFilingRelationships = (i: Industry) => ds<FilingRelationship[]>(i, "filingRelationships", []);
export const getSupplierProfiles = (i: Industry) => ds<SupplierProfile[]>(i, "supplierProfiles", []);
export const getMaterials = (i: Industry) => ds<RawMaterial[]>(i, "materials", []);
export const getShipments = (i: Industry) => ds<TradeShipment[]>(i, "shipments", []);
export const getMaterialLanes = (i: Industry) => ds<TradeShipment[]>(i, "materialLanes", []);
export const getPolicies = (i: Industry) => ds<Policy[]>(i, "policies", []);
export const getEsgProfiles = (i: Industry) => ds<EsgProfile[]>(i, "esg", []);
export const getGeoRisks = (i: Industry) => ds<GeoRisk[]>(i, "geo", []);
export const getCompareRadar = (i: Industry) => ds<unknown>(i, "compareRadar", null);
export const getMarketIntel = (i: Industry) =>
  ds<MarketIntel>(i, "marketIntel", { inventoryRatio: [], leadTimes: [], utilization: [] });
export const getAlerts = (i: Industry) => ds<AlertItem[]>(i, "alerts", []);
export const getPatents = (i: Industry) => ds<PatentRow[]>(i, "patents", []);

// Per-company corporate structure + SEC filings (keyed by company id).
export async function getHoldings(i: Industry, id: string): Promise<Holdings | null> {
  const all = await ds<Record<string, Holdings>>(i, "holdings", {});
  return all[id] ?? null;
}
export async function getFilings(i: Industry, id: string): Promise<Filing[]> {
  const all = await ds<Record<string, Filing[]>>(i, "filings", {});
  return all[id] ?? [];
}
// Multi-year financial history parsed from SEC XBRL company facts (keyed by company id).
export async function getFinancialHistory(i: Industry, id: string): Promise<FinancialHistory | null> {
  const all = await ds<Record<string, FinancialHistory>>(i, "financialHistory", {});
  return all[id] ?? null;
}
// Company intelligence: composite scores, risk register, cyber exposure, AI summary.
export async function getScores(i: Industry, id: string): Promise<Scores | null> {
  const all = await ds<Record<string, Scores>>(i, "scores", {});
  return all[id] ?? null;
}
export async function getRisks(i: Industry, id: string): Promise<Risk[]> {
  const all = await ds<Record<string, Risk[]>>(i, "risks", {});
  return all[id] ?? [];
}
export async function getAllRisks(i: Industry): Promise<Record<string, Risk[]>> {
  return ds<Record<string, Risk[]>>(i, "risks", {});
}
export async function getCyber(i: Industry, id: string): Promise<Cyber | null> {
  const all = await ds<Record<string, Cyber>>(i, "cyber", {});
  return all[id] ?? null;
}
export async function getCompanySummary(i: Industry, id: string): Promise<string | null> {
  const all = await ds<Record<string, string>>(i, "companySummary", {});
  return all[id] ?? null;
}

// --- Global (industry-independent) ---
export const getDataSources = () => ds<SourceInfo[]>("_global", "sources", []);
export const getChokepoints = () => ds<Chokepoint[]>("_global", "chokepoints", []);

export async function getCompany(i: Industry, id: string): Promise<Company | undefined> {
  return (await getCompanies(i)).find((c) => c.id === id);
}

// Locate the industry a company id actually belongs to (companies live in one
// industry). Lets the company page distinguish "tracked, but in another focus"
// (switching industry on a deep link) from a genuinely unknown id (real 404).
export async function findCompanyHome(id: string): Promise<{ industry: Industry; company: Company } | null> {
  for (const i of INDUSTRIES) {
    const company = await getCompany(i, id);
    if (company) return { industry: i, company };
  }
  return null;
}

// --- Dashboard bundle (Dashboard reads the whole IndustryData shape) ---
export async function getIndustryBundle(i: Industry): Promise<Pick<IndustryData,
  "kpis" | "companies" | "facilities" | "news" | "sankey" | "financials" | "deals" | "suppliers" | "research">
  & { radar: RadarAxis[] }> {
  const [kpis, companies, facilities, news, radar, sankey, financials, deals, suppliers, research] =
    await Promise.all([
      getKpis(i), getCompanies(i), getFacilities(i), getNews(i), getRadar(i),
      getSankey(i), getFinancialsSnapshot(i), getDeals(i), getSuppliers(i), getResearch(i),
    ]);
  return { kpis, companies, facilities, news, radar, sankey, financials, deals, suppliers, research };
}

// --- Derivations (identical logic to fixtures.ts, async inputs) ---
function hash(s: string): number {
  let h = 0;
  for (let idx = 0; idx < s.length; idx++) h = (h * 31 + s.charCodeAt(idx)) | 0;
  return Math.abs(h);
}
const DEFAULT_EXPOSURE = ["low", "medium", "high"] as const;

export async function getCompanyMeta(i: Industry, id: string): Promise<CompanyMeta> {
  const map = await ds<Record<string, CompanyMeta>>(i, "companyMeta", {});
  if (map[id]) return map[id];
  const c = await getCompany(i, id);
  const name = c?.name ?? id;
  const h = hash(id);
  return {
    ceo: "—", hq: "—", employees: `${20 + (h % 200)}k`, founded: `${1970 + (h % 45)}`,
    description: `${name} is a tracked ${i} company.`,
    healthScore: 50 + ((c?.changeYtd ?? 0) > 0 ? 20 : 5) + (h % 20),
    exposure: DEFAULT_EXPOSURE[h % 3],
    segments: [
      { name: "Core", share: 60 }, { name: "Adjacent", share: 25 }, { name: "Other", share: 15 },
    ],
  };
}

const PERIODS = ["Q3'23", "Q4'23", "Q1'24", "Q2'24", "Q3'24", "Q4'24"];
export async function getFinancialsTTM(i: Industry, companyId: string): Promise<FinancialTTMPoint[]> {
  // Real quarterly series (ETL: yahoo fetcher) when available; synthetic fallback below.
  const real = await ds<Record<string, FinancialTTMPoint[]>>(i, "financialsTTM", {});
  if (real[companyId]?.length) return real[companyId];
  const [snapshots, company] = await Promise.all([getFinancialsSnapshot(i), getCompany(i, companyId)]);
  const snap = snapshots.find(
    (f) => f.company.toLowerCase() === (company?.name ?? companyId).toLowerCase(),
  );
  if (!snap) return [];
  const factor = (idx: number) => 0.82 + idx * 0.036;
  return PERIODS.map((period, idx) => ({
    period,
    revenue: +(snap.revenue * factor(idx)).toFixed(1),
    profit: +(snap.profit * factor(idx)).toFixed(1),
    rnd: +(snap.rnd * factor(idx)).toFixed(2),
    capex: +(snap.capex * factor(idx)).toFixed(1),
  }));
}

function spendNum(s: string): number {
  const n = parseFloat(s.replace(/[^0-9.]/g, ""));
  return Number.isFinite(n) ? n : 1;
}
export async function getSupplyGraph(i: Industry): Promise<GraphData> {
  const [edges, companies] = await Promise.all([getSupplierEdges(i), getCompanies(i)]);
  const companyNames = new Set(companies.map((c) => c.name.toLowerCase()));
  const nodeMap = new Map<string, GraphNode>();
  const ensure = (name: string) => {
    if (!nodeMap.has(name)) {
      nodeMap.set(name, { id: name, name, group: companyNames.has(name.toLowerCase()) ? "company" : "supplier", val: 1 });
    }
    return nodeMap.get(name)!;
  };
  const links: GraphLink[] = edges.map((e) => {
    const v = spendNum(e.spend);
    ensure(e.buyer).val += v;
    ensure(e.supplier).val += v;
    return { source: e.supplier, target: e.buyer, value: v, material: e.material, spend: e.spend, tier: e.tier, risk: e.risk };
  });
  return { nodes: [...nodeMap.values()], links };
}

// Company → material → company flow (supplier supplies an input to a buyer).
// Buyer nodes carry a trailing space so a company that both supplies and buys
// stays two distinct columns (same trick the country sankey uses).
export async function getSupplierMaterialSankey(i: Industry): Promise<SankeyData> {
  const edges = await getSupplierEdges(i);
  const nodes: { name: string }[] = [];
  const index = new Map<string, number>();
  const node = (name: string) => {
    if (!index.has(name)) { index.set(name, nodes.length); nodes.push({ name }); }
    return index.get(name)!;
  };
  const links: SankeyData["links"] = [];
  for (const e of edges) {
    const v = spendNum(e.spend);
    links.push({ source: node(e.supplier), target: node(e.material), value: v });
    links.push({ source: node(e.material), target: node(`${e.buyer} `), value: v });
  }
  return { nodes, links, unit: "$B/yr" };
}
