// Property-based tests for relativeAgo(). Its input is the `date` field of
// news items pulled from external feeds, so it must cope with anything.
// Run with `npm test` (Node's built-in runner via tsx).
import { test } from "node:test";
import assert from "node:assert/strict";
import * as fc from "fast-check";
import { relativeAgo } from "./relative-time";

const UNITS = ["m", "h", "d", "mo", "y"] as const;
const SHAPE = /^(\d+(?:\.\d)?)(m|h|d|mo|y) ago$/;

const SEC = 1000;
const DAY = 86_400 * SEC;
const NOW = Date.UTC(2026, 11, 9, 12, 0, 0);

// Order outputs so "older" compares greater: unit first, then the number.
function rank(out: string): number {
  const m = SHAPE.exec(out);
  assert.ok(m, `unexpected output ${JSON.stringify(out)}`);
  return UNITS.indexOf(m[2] as (typeof UNITS)[number]) * 1e6 + Number(m[1]);
}

// Ages from "just now" to ~200 years, in milliseconds.
const age = fc.integer({ min: 0, max: 200 * 365 * DAY });

test("never throws; output is empty or '<n><unit> ago' with n >= 1", async () => {
  await fc.assert(
    fc.property(fc.oneof(fc.string(), fc.date({ noInvalidDate: true }).map((d) => d.toISOString())), fc.integer(), (s, now) => {
      const out = relativeAgo(s, now);
      if (out === "") return;
      const m = SHAPE.exec(out);
      assert.ok(m, `bad shape: ${JSON.stringify(out)} for ${JSON.stringify(s)}`);
      assert.ok(Number(m[1]) >= 1, `zero count: ${out} for ${JSON.stringify(s)}`);
    }),
  );
});

test("unparseable strings yield an empty string", async () => {
  await fc.assert(
    fc.property(fc.string(), (s) => {
      fc.pre(Number.isNaN(Date.parse(s)));
      assert.equal(relativeAgo(s, NOW), "");
    }),
  );
});

test("future timestamps clamp to '1m ago'", async () => {
  await fc.assert(
    fc.property(fc.integer({ min: 0, max: 50 * 365 * DAY }), (ahead) => {
      assert.equal(relativeAgo(new Date(NOW + ahead).toISOString(), NOW), "1m ago");
    }),
  );
});

test("an older item never reads as newer (monotonic in age)", async () => {
  await fc.assert(
    fc.property(age, age, (a, b) => {
      const [younger, older] = a <= b ? [a, b] : [b, a];
      const y = relativeAgo(new Date(NOW - younger).toISOString(), NOW);
      const o = relativeAgo(new Date(NOW - older).toISOString(), NOW);
      assert.ok(rank(o) >= rank(y), `${older}ms -> ${o} reads newer than ${younger}ms -> ${y}`);
    }),
  );
});

test("month bucket starts at 1mo (30 to 30.44 days used to print '0mo ago')", async () => {
  await fc.assert(
    fc.property(fc.integer({ min: 30 * DAY, max: Math.floor(30.44 * DAY) }), (ms) => {
      assert.equal(relativeAgo(new Date(NOW - ms).toISOString(), NOW), "1mo ago");
    }),
  );
});
