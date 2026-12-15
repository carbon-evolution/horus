// Supply-network merge logic for SupplierNetwork (pure, unit-tested; #74).
import type { FilingRelationship, RiskLevel, SupplierEdge } from "@/lib/types";

const RISK_RANK: Record<RiskLevel, number> = { low: 0, medium: 1, high: 2 };

export interface Counterpart {
  name: string;
  materials: string[];
  spend: string[];
  risk?: RiskLevel;        // curated edges only
  tier: number;
  filing?: FilingRelationship;
}

// Collapse parallel curated edges (same counterpart, different materials) into one node.
export function groupBy(edges: SupplierEdge[], key: "supplier" | "buyer"): Counterpart[] {
  const map = new Map<string, Counterpart>();
  for (const e of edges) {
    const name = e[key];
    const c = map.get(name) ?? { name, materials: [], spend: [], risk: e.risk, tier: e.tier };
    if (!c.materials.includes(e.material)) c.materials.push(e.material);
    c.spend.push(e.spend);
    if (c.risk && RISK_RANK[e.risk] > RISK_RANK[c.risk]) c.risk = e.risk;
    map.set(name, c);
  }
  return [...map.values()].sort((a, b) => RISK_RANK[b.risk ?? "low"] - RISK_RANK[a.risk ?? "low"]);
}

/** Curated counterparts first (by risk), then SEC-filing ones: the company's own
 *  filing before the counterpart's, then confidence, then most recent. A filing
 *  that names a curated counterpart is attached to it instead of duplicating it. */
export function mergeCounterparts(curated: Counterpart[], filings: FilingRelationship[]): Counterpart[] {
  const byName = new Map(curated.map((c) => [c.name.toLowerCase(), c]));
  const extra: Counterpart[] = [];
  const ranked = [...filings].sort(
    (a, b) =>
      Number(b.statedBy === "company") - Number(a.statedBy === "company") ||
      b.confidence - a.confidence ||
      (b.lastSeen ?? "").localeCompare(a.lastSeen ?? ""),
  );
  for (const f of ranked) {
    const hit = byName.get(f.counterpart.toLowerCase());
    if (hit) {
      hit.filing ??= f;
      continue;
    }
    const c: Counterpart = { name: f.counterpart, materials: [], spend: [], tier: 1, filing: f };
    byName.set(f.counterpart.toLowerCase(), c);
    extra.push(c);
  }
  return [...curated, ...extra];
}
