// Supply-network merge logic for SupplierNetwork (pure, unit-tested; #74).
import type { FilingRelationship, GraphData, GraphLink, GraphNode, RiskLevel, SupplierEdge } from "@/lib/types";

const RISK_RANK: Record<RiskLevel, number> = { low: 0, medium: 1, high: 2 };

export interface Counterpart {
  name: string;
  materials: string[];
  risk?: RiskLevel;        // curated edges only: the supplier's computed risk band (#94)
  tier: number;
  filing?: FilingRelationship;
}

// Collapse parallel curated edges (same counterpart, different materials) into one node.
export function groupBy(edges: SupplierEdge[], key: "supplier" | "buyer"): Counterpart[] {
  const map = new Map<string, Counterpart>();
  for (const e of edges) {
    const name = e[key];
    const c = map.get(name) ?? { name, materials: [], risk: e.risk ?? undefined, tier: e.tier };
    if (!c.materials.includes(e.material)) c.materials.push(e.material);
    if (e.risk && (!c.risk || RISK_RANK[e.risk] > RISK_RANK[c.risk])) c.risk = e.risk;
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
    const c: Counterpart = { name: f.counterpart, materials: [], tier: 1, filing: f };
    byName.set(f.counterpart.toLowerCase(), c);
    extra.push(c);
  }
  return [...curated, ...extra];
}

/** A filing link as supplier → buyer: upstream counterparts supply the company,
 *  downstream counterparts buy from it. */
export function filingPair(f: FilingRelationship): { supplier: string; buyer: string } {
  return f.side === "upstream" ? { supplier: f.counterpart, buyer: f.company } : { supplier: f.company, buyer: f.counterpart };
}

/** Supply Chain Map graph: curated edges (one unit each, coloured by the supplier's computed risk) plus
 *  SEC-filing links (#76), which are skipped when the same supplier → buyer pair
 *  is already curated. Tracked companies are "company" nodes; an untracked node
 *  that only ever buys is a "customer", otherwise a "supplier". */
export function buildSupplyGraph(
  edges: SupplierEdge[],
  filings: FilingRelationship[],
  trackedNames: Iterable<string>,
): GraphData {
  const tracked = new Set([...trackedNames].map((n) => n.toLowerCase()));
  const nodeMap = new Map<string, GraphNode & { supplies: boolean }>();
  const ensure = (name: string) => {
    let n = nodeMap.get(name);
    if (!n) {
      n = { id: name, name, group: tracked.has(name.toLowerCase()) ? "company" : "supplier", val: 1, supplies: false };
      nodeMap.set(name, n);
    }
    return n;
  };
  const pairKey = (s: string, b: string) => `${s.toLowerCase()}→${b.toLowerCase()}`;
  const seen = new Set<string>();
  const links: GraphLink[] = edges.map((e) => {
    const v = 1; // no public spend figures (#94): every link weighs the same
    ensure(e.buyer).val += v;
    const s = ensure(e.supplier);
    s.val += v;
    s.supplies = true;
    seen.add(pairKey(e.supplier, e.buyer));
    return { source: e.supplier, target: e.buyer, value: v, material: e.material, tier: e.tier, risk: e.risk ?? undefined, origin: "curated" };
  });
  for (const f of filings) {
    if (f.side === "partner") continue; // partnerships state no supply direction (#80)
    const { supplier, buyer } = filingPair(f);
    const k = pairKey(supplier, buyer);
    if (seen.has(k)) continue;
    seen.add(k);
    ensure(buyer).val += 1;
    const s = ensure(supplier);
    s.val += 1;
    s.supplies = true;
    links.push({
      source: supplier, target: buyer, value: 1, origin: "filing", document: f.document, url: f.url ?? null,
      statedBy: f.statedBy === "company" ? f.company : f.counterpart,
    });
  }
  const nodes: GraphNode[] = [...nodeMap.values()].map(({ supplies, ...n }) =>
    n.group === "supplier" && !supplies ? { ...n, group: "customer" } : n,
  );
  return { nodes, links };
}

/** Short filing name for labels: "10-K Item 1 (Business)" → "10-K", "Form 8-K" → "8-K". */
export function docShort(document: string | null | undefined): string {
  const d = String(document ?? "").replace(/^Form\s+/i, "");
  return d.split(" ")[0] || "filing";
}

/** Industry view of the dependency graph (#118): the curated supply links plus
 *  SEC-filing links between two tracked companies. Other filing mentions (a
 *  licensor, landlord or software vendor naming a conglomerate as a customer)
 *  are real but cover every business line, so they are opt-in. */
export function industryView(g: GraphData): { graph: GraphData; hiddenFilingLinks: number } {
  const group = new Map(g.nodes.map((n) => [n.id, n.group]));
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const id = (r: any): string => (r && typeof r === "object" ? r.id : r);
  const keep = g.links.filter((l) =>
    l.origin !== "filing" || (group.get(id(l.source)) === "company" && group.get(id(l.target)) === "company"));
  const used = new Set(keep.flatMap((l) => [id(l.source), id(l.target)]));
  return { graph: { nodes: g.nodes.filter((n) => used.has(n.id)), links: keep }, hiddenFilingLinks: g.links.length - keep.length };
}
