// /api/search input validation and matching (issue #64).
import { test } from "node:test";
import assert from "node:assert/strict";
import * as fc from "fast-check";
import { GROUP_LIMIT, MAX_QUERY_LENGTH, parseSearchParams, searchGroups, type SearchData } from "./search";
import { INDUSTRIES } from "./types";
import { getChokepoints, getCompanies, getFinancialsSnapshot, getMaterials, getShipments } from "./fixtures";

const P = (q: string) => new URLSearchParams(q);

test("parseSearchParams accepts known industries and normalises q", () => {
  for (const i of INDUSTRIES) {
    assert.deepEqual(parseSearchParams(P(`industry=${i}&q=%20%20TSMC%20`)), { ok: true, industry: i, q: "tsmc" });
  }
  assert.deepEqual(parseSearchParams(P("industry=ai")), { ok: true, industry: "ai", q: "" });
});

test("parseSearchParams rejects unknown or missing industry with 400", () => {
  for (const qs of ["q=x", "industry=&q=x", "industry=AI&q=x", "industry=__proto__&q=x", "industry=semiconductor%00&q=x", "industry=../ai&q=x"]) {
    const r = parseSearchParams(P(qs));
    assert.equal(r.ok, false, qs);
    if (!r.ok) { assert.equal(r.status, 400); assert.match(r.error, /industry/); }
  }
});

test("parseSearchParams caps q at MAX_QUERY_LENGTH after trimming", () => {
  assert.equal(parseSearchParams(P(`industry=ai&q=${"a".repeat(MAX_QUERY_LENGTH)}`)).ok, true);
  assert.equal(parseSearchParams(P(`industry=ai&q=${encodeURIComponent(` ${"a".repeat(MAX_QUERY_LENGTH)} `)}`)).ok, true);
  const r = parseSearchParams(P(`industry=ai&q=${"a".repeat(MAX_QUERY_LENGTH + 1)}`));
  assert.equal(r.ok, false);
  if (!r.ok) assert.match(r.error, /at most 64/);
});

test("parseSearchParams never throws and only ever yields a valid industry", async () => {
  await fc.assert(fc.property(fc.string(), fc.string(), (industry, q) => {
    const r = parseSearchParams(new URLSearchParams({ industry, q }));
    if (r.ok) {
      assert.ok((INDUSTRIES as readonly string[]).includes(r.industry));
      assert.ok(r.q.length <= MAX_QUERY_LENGTH);
      assert.equal(r.q, r.q.trim().toLowerCase());
    }
  }));
});

const data = (i: (typeof INDUSTRIES)[number]): SearchData => ({
  companies: getCompanies(i), materials: getMaterials(i), chokepoints: getChokepoints(),
  shipments: getShipments(i), lanes: [], financials: getFinancialsSnapshot(i),
});

test("company search matches name or ticker and links to the company page", () => {
  const groups = searchGroups("semiconductor", "tsm", data("semiconductor"));
  const companies = groups.find((g) => g.name === "Companies");
  assert.ok(companies);
  assert.deepEqual(companies.items.map((h) => h.id), ["tsmc"]);
  assert.equal(companies.items[0].href, "/semiconductor/companies/tsmc");
  const byTicker = searchGroups("semiconductor", "nvda", data("semiconductor")).find((g) => g.name === "Companies");
  assert.equal(byTicker?.items[0].id, "nvidia");
});

test("keyword intents pull in whole groups; results are capped and sorted", () => {
  const strait = searchGroups("ai", "strait", data("ai"));
  assert.ok(strait.some((g) => g.name === "Maritime Chokepoints"));

  const rev = searchGroups("battery", "revenue", data("battery")).find((g) => g.name === "Revenue & Profit");
  assert.ok(rev && rev.items.length === Math.min(GROUP_LIMIT, getFinancialsSnapshot("battery").length));
  const revenues = rev.items.map((h) => Number(/Revenue \$([\d.]+)B/.exec(h.sub)?.[1]));
  assert.deepEqual(revenues, [...revenues].sort((a, b) => b - a));

  for (const g of searchGroups("semiconductor", "a", data("semiconductor"))) assert.ok(g.items.length <= GROUP_LIMIT, g.name);
});

test("empty query or no match yields no groups; trade hits are de-duplicated", () => {
  assert.deepEqual(searchGroups("ai", "", data("ai")), []);
  assert.deepEqual(searchGroups("ai", "zzzz-no-such-thing", data("ai")), []);
  const lane = { lane: "A → B", origin: "A", destination: "B", commodity: "Wafers", volume: "$1B/yr", mode: "sea", risk: "low" } as never;
  const d = { ...data("ai"), shipments: [lane, lane], lanes: [lane] };
  const trade = searchGroups("ai", "wafers", d).find((g) => g.name === "Trade & Shipments");
  assert.equal(trade?.items.length, 1);
});

test("every hit href stays inside the requested industry", async () => {
  await fc.assert(fc.property(fc.constantFrom(...INDUSTRIES), fc.string({ maxLength: 4 }), (i, q) => {
    for (const g of searchGroups(i, q.toLowerCase(), data(i))) {
      for (const h of g.items) assert.ok(h.href.startsWith(`/${i}/`), h.href);
    }
  }));
});

test("a company without a profit figure says so (#137)", () => {
  const financials = [{ company: "Broadcom", revenue: 106.5, profit: null, rnd: null, capex: null }];
  const groups = searchGroups("semiconductor", "broadcom", { ...data("semiconductor"), financials });
  assert.match(JSON.stringify(groups), /Profit not reported/);
  assert.doesNotMatch(JSON.stringify(groups), /null/);
});
