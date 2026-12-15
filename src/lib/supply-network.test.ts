import { test } from "node:test";
import assert from "node:assert/strict";
import { groupBy, mergeCounterparts } from "./supply-network";
import type { FilingRelationship, SupplierEdge } from "./types";

const edge = (supplier: string, buyer: string, risk: SupplierEdge["risk"], material = "Logic"): SupplierEdge =>
  ({ supplier, buyer, risk, material, spend: "$1B", tier: 1 });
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
