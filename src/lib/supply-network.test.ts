import { test } from "node:test";
import assert from "node:assert/strict";
import { groupBy, mergeCounterparts } from "./supply-network";
import type { FilingRelationship, SupplierEdge } from "./types";

const edge = (supplier: string, buyer: string, risk: SupplierEdge["risk"], material = "Logic"): SupplierEdge =>
  ({ supplier, buyer, risk, material, tier: 1 });
const fil = (counterpart: string, statedBy: FilingRelationship["statedBy"], confidence = 0.98, lastSeen = "2026-02-25"): FilingRelationship =>
  ({ company: "NVIDIA", counterpart, side: "upstream", statedBy, document: "10-K Item 1 (Business)", url: "https://www.sec.gov/x", lastSeen, confidence, source: "SEC EDGAR via GDELT Cloud" });

test("curated counterparts keep risk order and come first", () => {
  const curated = groupBy([edge("SK hynix", "NVIDIA", "medium"), edge("TSMC", "NVIDIA", "high")], "supplier");
  const out = mergeCounterparts(curated, [fil("Micron", "company")]);
  assert.deepEqual(out.map((c) => c.name), ["TSMC", "SK hynix", "Micron"]);
  assert.equal(out[2].risk, undefined); // filing-only: no invented risk
});

test("a filing naming a curated counterpart attaches instead of duplicating", () => {
  const out = mergeCounterparts(groupBy([edge("TSMC", "NVIDIA", "high")], "supplier"), [fil("tsmc", "company")]);
  assert.equal(out.length, 1);
  assert.equal(out[0].filing?.document, "10-K Item 1 (Business)");
});

test("filing-only links rank own filing first, then confidence, then recency", () => {
  const out = mergeCounterparts([], [
    fil("Rambus", "counterpart", 0.99, "2026-11-01"),
    fil("Wistron", "company", 0.95),
    fil("Fabrinet", "company", 0.98, "2025-01-01"),
    fil("Micron", "company", 0.98, "2026-02-25"),
  ]);
  assert.deepEqual(out.map((c) => c.name), ["Micron", "Fabrinet", "Wistron", "Rambus"]);
});

import { buildSupplyGraph, filingPair } from "./supply-network";


test("filing links: upstream counterparts supply the company, downstream ones buy", () => {
  assert.deepEqual(filingPair(fil("Micron", "company")), { supplier: "Micron", buyer: "NVIDIA" });
  assert.deepEqual(filingPair({ ...fil("HP", "counterpart"), side: "downstream" }), { supplier: "NVIDIA", buyer: "HP" });
});

test("supply graph merges filing links without duplicating curated pairs", () => {
  const g = buildSupplyGraph(
    [edge("TSMC", "NVIDIA", "high")],
    [fil("TSMC", "company"), fil("Micron", "company"), { ...fil("HP", "counterpart"), side: "downstream" }],
    ["NVIDIA", "TSMC", "Micron"],
  );
  assert.equal(g.links.length, 3);                                 // TSMC→NVIDIA once (curated)
  const curated = g.links.find((l) => l.source === "TSMC")!;
  assert.equal(curated.origin, "curated");
  assert.equal(curated.risk, "high");
  const hp = g.links.find((l) => l.target === "HP")!;
  assert.equal(hp.origin, "filing");
  assert.equal(hp.statedBy, "HP");                                 // HP's filing states it
  assert.equal(hp.risk, undefined);                                // no invented risk
  const group = Object.fromEntries(g.nodes.map((n) => [n.name, n.group]));
  assert.deepEqual(group, { TSMC: "company", NVIDIA: "company", Micron: "company", HP: "customer" });
});

test("partner rows stay off the directional supply graph", () => {
  const g = buildSupplyGraph([], [{ ...fil("Lear", "counterpart"), side: "partner", kind: "partner" }, fil("Micron", "company")], ["NVIDIA"]);
  assert.deepEqual(g.links.map((l) => `${l.source}->${l.target}`), ["Micron->NVIDIA"]);
});

import { docShort } from "./supply-network";

test("short filing labels", () => {
  assert.equal(docShort("10-K Item 1 (Business)"), "10-K");
  assert.equal(docShort("Form 8-K"), "8-K");
  assert.equal(docShort("S-1/F-1 Risk Factors"), "S-1/F-1");
  assert.equal(docShort(null), "filing");
});

import { industryView } from "./supply-network";

test("industry view keeps curated links and filing links between tracked companies only", () => {
  const g = buildSupplyGraph(
    [edge("Panasonic", "Tesla", "medium", "Cells")],
    [
      { ...fil("Ceva", "counterpart"), company: "Panasonic" },               // licensor naming Panasonic: any business line
      { ...fil("CATL", "company"), company: "Tesla" },                       // tracked ↔ tracked
    ],
    ["Tesla", "Panasonic", "CATL"],
  );
  const { graph, hiddenFilingLinks } = industryView(g);
  assert.deepEqual(graph.links.map((l) => `${l.source}->${l.target}`).sort(), ["CATL->Tesla", "Panasonic->Tesla"]);
  assert.equal(hiddenFilingLinks, 1);
  assert.ok(!graph.nodes.some((n) => n.name === "Ceva"));                    // orphaned node dropped
});
