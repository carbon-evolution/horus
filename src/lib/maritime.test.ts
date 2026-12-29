// Sea-lane routing heuristic (maritime.ts) used by the chokepoint exposure views.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as fc from "fast-check";
import {
  CHOKEPOINT_COORD, COUNTRY_COORD, SEA_VIA, chokepointsForLane, regionOf, seaVia, volumeToBillions,
} from "./maritime";

test("regionOf maps known countries and marks the rest unknown", () => {
  assert.equal(regionOf("Taiwan"), "EA");
  assert.equal(regionOf("Netherlands"), "EU");
  assert.equal(regionOf("Saudi Arabia"), "GULF");
  assert.equal(regionOf("Chile"), "SAM_P");
  assert.equal(regionOf("Russia"), "?"); // deliberately unmapped
  assert.equal(regionOf("Atlantis"), "?");
});

test("well-known lanes transit the expected chokepoints", () => {
  const cases: [string, string, string[]][] = [
    ["Netherlands", "Taiwan", ["Suez Canal", "Strait of Malacca", "South China Sea", "Taiwan Strait"]],
    ["Saudi Arabia", "Japan", ["Strait of Hormuz", "Strait of Malacca", "South China Sea"]],
    ["Chile", "China", ["Taiwan Strait"]],
    ["Australia", "South Korea", ["South China Sea", "Taiwan Strait"]],
    ["Brazil", "China", ["Panama Canal"]],
    ["Germany", "USA", []],
    ["China", "Japan", []], // intra-basin hop
    ["China", "Taiwan", ["Taiwan Strait"]],
    ["Russia", "Taiwan", ["Taiwan Strait"]], // unknown region, Taiwan endpoint still counts
    ["Russia", "China", []],
  ];
  for (const [a, b, want] of cases) assert.deepEqual(chokepointsForLane(a, b).sort(), [...want].sort(), `${a} -> ${b}`);
});

test("lanes are symmetric and only name chokepoints that have coordinates", async () => {
  const countries = Object.keys(COUNTRY_COORD);
  await fc.assert(fc.property(fc.constantFrom(...countries), fc.constantFrom(...countries), (a, b) => {
    const ab = chokepointsForLane(a, b);
    assert.deepEqual([...ab].sort(), [...chokepointsForLane(b, a)].sort());
    assert.equal(new Set(ab).size, ab.length);
    for (const cp of ab) assert.ok(cp in CHOKEPOINT_COORD, cp);
  }));
});

test("volumeToBillions parses $B and $M volumes", () => {
  assert.equal(volumeToBillions("$1.8B/yr"), 1.8);
  assert.equal(volumeToBillions("$712M/yr"), 0.712);
  assert.equal(volumeToBillions("42"), 42);
  assert.equal(volumeToBillions("n/a"), 0);
});

test("seaVia works in both directions and every waypoint is a real coordinate", () => {
  assert.deepEqual(seaVia("Suez Canal", "Strait of Malacca"), [...SEA_VIA["Strait of Malacca>Suez Canal"]].reverse());
  assert.equal(seaVia("Strait of Malacca", "Suez Canal"), SEA_VIA["Strait of Malacca>Suez Canal"]);
  assert.deepEqual(seaVia("Nowhere", "Elsewhere"), []);
  for (const [key, pts] of Object.entries(SEA_VIA)) {
    const [a, b] = key.split(">");
    assert.ok(a in CHOKEPOINT_COORD || a in COUNTRY_COORD, a);
    assert.ok(b in CHOKEPOINT_COORD || b in COUNTRY_COORD, b);
    for (const [lat, lng] of pts) assert.ok(Math.abs(lat) <= 90 && Math.abs(lng) <= 180, key);
  }
  for (const [name, [lat, lng]] of [...Object.entries(COUNTRY_COORD), ...Object.entries(CHOKEPOINT_COORD)]) {
    assert.ok(Math.abs(lat) <= 90 && Math.abs(lng) <= 180, name);
  }
});
