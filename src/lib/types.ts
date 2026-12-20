export const INDUSTRIES = ["semiconductor", "ai", "battery"] as const;
export type Industry = (typeof INDUSTRIES)[number];

export const INDUSTRY_LABEL: Record<Industry, string> = {
  semiconductor: "Semiconductor",
  ai: "AI Industry",
  battery: "Battery Industry",
};

export type RiskLevel = "low" | "medium" | "high";

export interface Kpi {
  label: string;
  value: string;
  icon: string; // lucide icon name
  accent: string; // hex
  sub?: string; // what the count counts (#90)
}

export interface Company {
  id: string;
  name: string;
  ticker: string;
  marketCap: string;
  price: string;
  change24h: number | null; // null: no price history
  changeYtd: number | null;
}

export type FacilityType = "fab" | "backend" | "rnd" | "hq" | "refinery";
export type FacilityStatus = "operating" | "planned" | "construction" | "risk";
export interface Facility {
  id: string;
  companyId: string;
  name: string;
  lat: number;
  lng: number;
  city: string;
  country: string;
  type: FacilityType;
  status: FacilityStatus;
}

export interface NewsItem {
  id: string;
  company: string;
  headline: string;
  impact: RiskLevel;
  impactLabel: string;
  ago: string;      // ingest-time snapshot; stale for old items — prefer `date`
  date?: string;    // ISO publication date; UI derives the relative time live
  provider?: string; // publisher or feed (GDELT domain, or Yahoo Finance provider, #70)
  url?: string | null; // article link (#80)
  sentiment?: "positive" | "neutral" | "negative";
  // Enrichment (sources/news_enrich.py) — optional so un-enriched items still type.
  category?: string;
  impactScore?: number;
  confidence?: number;
  geo?: string;
  relatedCompanies?: string[];
}

export interface RadarAxis {
  axis: string;
  value: number; // 0-100 risk
}

export interface SankeyNode {
  name: string;
}
export interface SankeyLink {
  source: number;
  target: number;
  value: number;
  share?: number;      // producer share of supply (%) when value is a traded amount (#112)
  noTrade?: boolean;   // no trade data for this producer / material: drawn dashed at minimum width
}
export interface SankeyData {
  nodes: SankeyNode[];
  links: SankeyLink[];
  unit?: string; // e.g. "$M imported in 2024" when link values are real trade volumes
  basis?: string;
}

export interface FinancialSeriesPoint {
  company: string;
  revenue: number;
  profit: number | null; // null when one of the four quarters has no figure
  rnd: number | null; // null when not reported (e.g. Amazon has no R&D line)
  capex: number | null;
  asOf?: string; // last quarter in the TTM sum
  source?: string;
}

/** A deal from evidence (#86): a filing, or a headline that states it. */
export interface Deal {
  date: string; // YYYY-MM-DD
  parties: string; // "A ↔ B", or "A" when the counterparty isn't named
  type: string;
  value: string; // "$35.0B" or "Undisclosed"
  description: string;
  companyId?: string;
  company?: string;
  counterparty?: string | null;
  valueUsd?: number | null;
  source?: string; // "SEC 8-K Item 1.01", "DART major-event report", "News · Reuters"…
  url?: string | null;
  evidence?: "filing" | "news";
}

// Highest-risk suppliers (etl/sources/supplier_intel.py, #94): no spend (no source).
export interface Supplier {
  name: string;
  category: string;
  risk: RiskLevel | null;
  overallRisk?: number;
  buyers?: number;
}

export interface ResearchRow {
  company: string;
  rndExpense: string;
  rndPctRevenue: string;
  patents: string;
  rndUsdB?: number | null;   // etl/sources/research.py (#112): null when no R&D line is reported
  rndPct?: number | null;
  source?: string;
}

// --- Companies section ---
export interface CompanySegment {
  name: string;
  share: number; // % of revenue
}
/** Company details (#82): only facts with a source; any field may be missing. */
export interface CompanyMeta {
  ceo?: string;
  ceoTitle?: string; // set when the top executive's title is not "CEO" (e.g. Chairman & GM)
  ceoSince?: string; // YYYY-MM-DD
  hq?: string;
  country?: string;
  employees?: string;
  employeesAsOf?: string; // YYYY-MM-DD
  founded?: string;
  description?: string;
  summary?: string; // business summary (Yahoo Finance profile)
  website?: string;
  qid?: string | null; // Wikidata item
  source?: string | null; // e.g. "Wikidata + Yahoo Finance"
  sources?: Record<string, string>; // field -> source
  retrieved?: string; // YYYY-MM-DD
  note?: string;
  healthScore?: number; // 0-100, only from real financials
  exposure?: RiskLevel; // supply-chain exposure, only when assessed
  segments?: CompanySegment[]; // only from reported segment revenue
}
/** One reported quarter, $B USD (#84). Missing line items are null, never estimated. */
export interface FinancialTTMPoint {
  period: string; // calendar quarter of `end`, e.g. "Q3'26"
  end?: string; // period-end date YYYY-MM-DD
  revenue: number;
  profit: number | null;
  opIncome?: number | null;
  rnd: number | null;
  capex: number | null;
  currency?: string; // reporting currency before conversion
  source?: string; // e.g. "SEC 10-Q", "DART Q3 report", "Yahoo Finance"
  filed?: string;
  url?: string; // the filing
}
/** 0-100 from reported statements; sources/quarterly.py (#84). */
export interface FinancialHealth {
  score: number;
  asOf: string;
  inputs: { netMargin?: number; revenueGrowth?: number; currentRatio?: number; debtToEquity?: number };
  method: string;
  source: string;
  currency: string;
  fxToUsd: number;
  fxDate: string;
  retrieved: string;
}
export interface FinancialCheckCell { filing: number; yahoo: number; diffPct: number | null }
/** Yahoo Finance vs government filings (SEC EDGAR, Korea DART, TWSE/MOPS). */
export interface FinancialCheck {
  authority: string;
  status: "matches" | "differs";
  maxDiffPct: number | null;
  checked: string;
  url?: string;
  quarters: { end: string; period?: string; revenue?: FinancialCheckCell; profit?: FinancialCheckCell }[];
}
// Cross-company corporate structure (Wikidata: parent P127, subsidiary P355, owner-of P1830).
export interface Holdings {
  parent: string | null;
  subsidiaries: string[];
  investments: string[];
}
// A recent SEC EDGAR filing (incl. M&A 8-K items), linked to the source document.
export interface Filing {
  form: string;
  date: string;
  label: string;
  href: string;
}
// Multi-year annual series parsed from SEC XBRL company-facts (10-K / 20-F).
// Each value is in USD billions. Metrics absent from a filer's facts are omitted.
export interface FinancialHistoryPoint {
  year: number;
  val: number;
}
export interface FinancialHistory {
  rnd?: FinancialHistoryPoint[];
  capex?: FinancialHistoryPoint[];
  acquisitions?: FinancialHistoryPoint[];
  revenue?: FinancialHistoryPoint[];
  netIncome?: FinancialHistoryPoint[];
  source?: string; // provenance: SEC EDGAR XBRL (US filers) or Yahoo (foreign filers)
}
// Composite per-company risk scores (0-100, higher = more risk); sources/scores.py.
export interface ScoreTrendPoint { period: string; value: number; }
export interface Scores {
  // null = no data for that factor (#84 financials, #92 the rest); overall re-weights over the others
  supplierDependency: number | null; customerDependency: number | null; esg: number | null;
  cyber: number | null; financial: number | null; geopolitical: number | null;
  overall: number; band: string;
  trend: ScoreTrendPoint[]; // computed monthly points only (no seeded back-history since #84)
  factors: Record<string, Record<string, number | boolean | string>>;
}
// Derived risk register item; sources/risks.py. probability/confidence are 0..1.
export interface Risk {
  id: string; category: string; title: string;
  severity: number; probability: number;
  financialImpactUsd: number; timeToRecoveryDays: number;
  impactedSuppliers: string[]; impactedFacilities: string[];
  recommendedActions: string[]; confidence: number; source: string;
}
// Per-company cyber exposure; sources/cyber.py (derived, not a commercial rating).
export interface CyberCve { id: string; cvss: number; vendor: string; }
export interface CyberKev { id: string; name: string; }
export interface CyberBreach { title: string; date: string; }
export interface Cyber {
  score: number | null; band: string | null; // null = not checked: no NVD vendor or query failed (#92)
  recentCves: CyberCve[]; kevHits: CyberKev[]; breaches: CyberBreach[];
  vendor?: string | null; checked?: boolean; note?: string | null;
}
// THOTH incident record (#92): clustered cyber incidents from news, leak claims and filings.
export interface CyberIncident {
  start: string; end: string; headlines: number; leak: number; filing: number; severe: boolean;
  sample: { date: string; title: string; original?: string | null; url?: string | null; source?: string | null }[];
}
export interface CyberPosture {
  score: number; incidentCount: number; leakClaims: number; filings: number;
  incidents: CyberIncident[]; thothId: string; exportedAt?: string | null; source: string;
}
export interface PatentCategory {
  name: string;
  count: number;
}
export interface PatentRow {
  company: string;
  total: number;
  pending: number | null; // null when not stated
  categories: PatentCategory[];
  // Company-stated counts from SEC annual reports (etl/sources/sec_patents.py, #100)
  scope?: string;      // worldwide, US only, sum of stated regions, patent families, ...
  asOf?: string;
  form?: string;
  url?: string;
  statement?: string;
  source?: string;
}

// --- Supply Chain section ---
// Supplier Intelligence profile (sources/supplier_intel.py).
export interface SupplierProfile {
  name: string;
  country: string | null;
  companyId: string | null;   // set when the supplier is a tracked company
  tier: number;
  products: string[];
  buyers: string[];
  tracked?: boolean;          // financial/cyber/ESG come from its own computed scores
  overallRisk: number | null; // mean of the known sub-scores; null when none is known
  overallBand: RiskLevel | null;
  riskInputs?: number;
  risk: { financial: number | null; cyber: number | null; esg: number | null; political: number | null; disaster: number | null };
  dependency: { soleSource: boolean; alternates: number };
}
export interface SupplierEdge {
  buyer: string;
  supplier: string;
  tier: 1 | 2 | 3;
  material: string;
  risk?: RiskLevel | null;   // the supplier's computed risk band (#94)
  source?: string;           // "curated"
  verification?: EdgeVerification;   // etl/sources/sec_edges.py (#110)
}
export interface EdgeEvidence { filer: string; names: string; form: string; date: string; url: string }
export interface EdgeVerification {
  status: "named in filing" | "not named in filings" | "no SEC filer" | "check failed";
  evidence: EdgeEvidence[];
}
// Supplier/customer stated in an SEC filing (etl/sources/gdelt_relationships.py, #74).
export interface FilingRelationship {
  company: string;
  counterpart: string;
  side: "upstream" | "downstream" | "partner"; // partner: no supply direction (#80)
  statedBy: "company" | "counterpart"; // whose filing states it
  document: string;                    // e.g. "10-K Item 1 (Business)"
  url?: string | null;                 // EDGAR filing index
  lastSeen?: string | null;
  confidence: number;
  source: string;
  kind?: string | null;  // partner rows: partner | counterparty | material_event
  event?: string | null; // 8-K event, e.g. "material agreement"
}
export interface ProducerShare {
  country: string;
  share: number; // % of global output
  tradeValueUsd?: number | null; // 2024 imports from this producer (UN Comtrade mirror, #112)
}
export interface MaterialRestriction { title: string; authority: string; }
// Export measures notified to the WTO by the material's top producers (etl/sources/wto_qr.py, #104).
export interface WtoQrMeasure {
  country: string; id: number; inForce: string | null; description: string; legalBasis: string;
  measure: string; lines: number; broad: boolean; url: string;
}
export interface WtoQr { hs6: string; checked: string[]; measures: WtoQrMeasure[]; source: string }
export interface MaterialPricePoint { period: string; value: number; }
export interface RawMaterial {
  id: string;
  name: string;
  category: string;
  price: string;
  concentration: number; // top-3 sourcing concentration %
  supplyRisk: RiskLevel;
  topProducers: ProducerShare[];
  usedIn: string;
  source?: string;  // provenance of the producer shares (UN Comtrade HS code, or USGS/Statista estimate)
  // Deep intelligence (sources/materials_intel.py) — optional so un-enriched still types.
  strategicImportance?: number;   // removed (#112): was derived from a curated label
  producerRisk?: { score: number; coveredShare: number; source: string } | null;
  supplyRiskScore?: number | null;
  riskMethod?: string;
  curatedRisk?: RiskLevel;
  trade?: { hs: string; year: number; importers: string; source: string; covers?: string | null };
  strategicLabel?: string;
  globalProduction?: string;
  topProducerShare?: number;   // share of the largest producer country (%)
  shortageStatus?: string;
  recyclability?: string;
  alternatives?: string[];
  environmentalConcern?: string;
  exportRestrictions?: MaterialRestriction[];
  wtoQr?: WtoQr;
  priceHistory?: MaterialPricePoint[];   // only from a dated price source (none yet, #96)
  priceSource?: string;                  // "curated estimate, undated" unless a priced source is named
}
export type ShipMode = "sea" | "air" | "rail";
export interface TradeShipment {
  lane: string;
  origin: string;
  destination: string;
  mode: ShipMode;
  commodity: string;
  volume: string;
  tariff: string;
  risk: RiskLevel;
}
export interface GraphNode {
  id: string;
  name: string;
  group: "company" | "supplier" | "customer" | "material"; // customer: untracked, only ever a buyer
  val: number;
}
export interface GraphLink {
  source: string; // supplier — the dependency flows source → target
  target: string; // buyer — depends on the supplier
  value: number;
  material?: string;
  tier?: 1 | 2 | 3;
  risk?: RiskLevel;
  // SEC-filing link (#76): no risk; who states it and where.
  origin?: "curated" | "filing";
  document?: string;
  url?: string | null;
  statedBy?: string; // name of the company whose filing states it
}
export interface GraphData {
  nodes: GraphNode[];
  links: GraphLink[];
}

// --- Risk & Compliance section ---
export interface Policy {
  id: string;
  title: string;
  authority: string;
  region: string;
  date: string;
  severity: RiskLevel;
  targets: string[];
  summary: string;
}
// Product-regulation notices filed with the WTO (etl/sources/wto_eping.py, #106).
export interface RegNotice {
  id: string; symbol: string; member: string; area: string; type: string; date: string | null;
  commentDeadline: string | null; entryIntoForce: string | null; title: string; summary: string;
  products: string; hsCodes: string[]; matched: string; url: string | null;
}
export interface EsgProfile {
  company: string;
  scope1: number; // MtCO2e
  scope2: number;
  scope3: number;
  waterRisk: RiskLevel; // scarcity exposure at production sites
  netZeroTarget: string;
  ethicalSourcing: RiskLevel; // supply-loop compliance risk
}
export interface Chokepoint {
  name: string;
  share: string; // e.g. "~40% of global chip trade"
  risk: RiskLevel;
}
export interface GeoRisk {
  country: string;
  flag: string;
  tension: number | null; // political instability 0-100 = 100 - World Bank WGI political stability (#92)
  role: string;
  localization?: number | null; // no source: not shown (#92)
  chokepoints: string[];
  iso3?: string;
  stabilityScore?: number | null;
  year?: string | null;
  tensionSource?: string | null;
  roleSource?: "curated" | "derived";
  sites?: number;
}

// --- Data & Analytics + Monitoring sections ---
export interface MarketMover { id: string; name: string; ticker: string; changePct: number; }
export interface MarketLeader { id: string; name: string; ticker: string; marketCap: string; capSharePct: number; }
// Live sector snapshot derived from real Yahoo quotes (sources/derive.py).
export interface MarketSnapshot {
  totalMarketCap: string;      // formatted sum across tracked companies, e.g. "$14.2T"
  tracked: number;             // # companies with a market cap
  advancers: number;           // 24h up
  decliners: number;           // 24h down
  avgYtdPct: number | null;         // mean YTD % across tracked companies
  top3ConcentrationPct: number; // share of total cap held by the 3 largest
  topGainers: MarketMover[];   // best 24h movers (only names that rose)
  asOf?: string;
  topLosers: MarketMover[];    // worst 24h movers
  leaders: MarketLeader[];     // largest by market cap, with cap share
}
export interface MarketIntel {
  inventoryRatio: { period: string; value: number; companies?: number }[]; // median days of inventory (#90)
  inventorySource?: string | null;
  inventoryMethod?: string | null;
  leadTimes: { component: string; weeks: number; delta: number }[]; // delta vs prior quarter
  utilization: { segment: string; pct: number }[];
  marketSnapshot?: MarketSnapshot; // live, derived from company quotes
}
// US goods trade by partner (etl/sources/census_trade.py, #102). Values in $ millions.
export interface UsTradeMonth { month: string; exports: number; imports: number; balance: number }
export interface UsTradeCountry {
  country: string; code: string; latestMonth: string; months: UsTradeMonth[];
  lastFullYear: number | null; yearTotals: { exports: number; imports: number; balance: number } | null;
  unit: string; url: string; source: string;
}
export interface SourceInfo {
  name: string;
  provides: string;
  cadence: string;
  lastSync: string;
  lastSyncAt?: string;
  status: "healthy" | "degraded" | "offline" | "pending" | "curated";
  free: boolean;
  kind?: "feed" | "curated";
  note?: string;
}
export interface AlertItem {
  id: string;
  severity: RiskLevel;
  title: string;
  entity: string;
  href: string; // deep-link to the affected page
  ago: string;
}

export interface IndustryData {
  kpis: Kpi[];
  companies: Company[];
  facilities: Facility[];
  news: NewsItem[];
  sankey: SankeyData;
  financials: FinancialSeriesPoint[];
  deals: Deal[];
  suppliers: Supplier[];
  research: ResearchRow[];
  // Optional richer fixtures; provider fills defaults when absent.
  companyMeta?: Record<string, CompanyMeta>;
  patents?: PatentRow[];
  supplierEdges?: SupplierEdge[];
  materials?: RawMaterial[];
  shipments?: TradeShipment[];
}
