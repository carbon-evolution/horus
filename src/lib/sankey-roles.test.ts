import { test } from "node:test";
import assert from "node:assert/strict";
import { sankeyRoles } from "./sankey-roles";

const nodes = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `n${i}` }));

test("two-column flow: link ends are materials", () => {
  const role = sankeyRoles({ nodes: nodes(3), links: [{ source: 0, target: 1, value: 80 }, { source: 2, target: 1, value: 20 }] });
  assert.deepEqual([0, 1, 2].map(role), ["origin", "material", "origin"]);
});

test("three-column flow keeps origin, material and destination", () => {
  const role = sankeyRoles({ nodes: nodes(3), links: [{ source: 0, target: 1, value: 5 }, { source: 1, target: 2, value: 5 }] });
  assert.deepEqual([0, 1, 2].map(role), ["origin", "material", "dest"]);
});
