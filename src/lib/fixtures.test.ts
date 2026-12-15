// Integrity of the seed fixtures (fixtures.ts over data*.ts). `npm run
// dump:fixtures` writes these to etl/seeds/fixtures, which the ETL loads first,
// so a broken fixture becomes a broken page before any live data arrives.
import { test } from "node:test";
import assert from "node:assert/strict";
import { INDUSTRIES } from "./types";
import * as F from "./fixtures";

const RISK = ["low", "medium", "high"];

for (const i of INDUSTRIES) {
  test(`${i}: company ids are unique slugs and lookups agree`, () => {
    const companies = F.getCompanies(i);
    assert.ok(companies.length >= 10);
    const ids = companies.map((c) => c.id);
    assert.equal(new Set(ids).size, ids.length, "duplicate company id");
    for (const c of companies) {
      assert.match(c.id, /^[a-z0-9-]+$/, c.id);
      assert.ok(c.name && c.ticker, c.id);
      assert.equal(F.getCompany(i, c.id), c);
    }
    assert.equal(F.getCompany(i, "no-such-company"), undefined);
  });

  test(`${i}: facilities have valid coordinates, kinds and owners`, () => {
    const ids = new Set(F.getCompanies(i).map((c) => c.id));
    const fac = F.getFacilities(i);
    assert.ok(fac.length > 0);
    assert.equal(new Set(fac.map((f) => f.id)).size, fac.length, "duplicate facility id");
    for (const f of fac) {
      assert.ok(f.lat >= -90 && f.lat <= 90 && f.lng >= -180 && f.lng <= 180, f.id);
      assert.ok(["fab", "backend", "rnd", "hq", "refinery"].includes(f.type), f.id);
      assert.ok(["operating", "planned", "construction", "risk"].includes(f.status), f.id);
      assert.ok(ids.has(f.companyId), `${f.id} -> unknown company ${f.companyId}`);
    }
  });

  test(`${i}: sankey links reference existing nodes with positive values`, () => {
    const { nodes, links } = F.getSankey(i);
    assert.ok(nodes.length > 0 && links.length > 0);
    for (const l of links) {
      assert.ok(Number.isInteger(l.source) && l.source >= 0 && l.source < nodes.length);
      assert.ok(Number.isInteger(l.target) && l.target >= 0 && l.target < nodes.length);
      assert.notEqual(l.source, l.target);
      assert.ok(l.value > 0);
    }
  });

  test(`${i}: risk scores are 0-100 and the dashboard radar mirrors the sector composite`, () => {
    const compare = F.getCompareRadar(i);
    const composite = compare.find((s) => s.entity === "Sector Composite");
    assert.ok(composite, "Sector Composite series");
    for (const s of compare) {
      assert.equal(s.axes.length, 8, s.entity);
      for (const a of s.axes) assert.ok(a.value >= 0 && a.value <= 100, `${s.entity} ${a.axis}`);
    }
    const radar = F.getRadar(i);
    assert.equal(radar.length, 8);
    assert.deepEqual(radar.map((a) => a.value), composite.axes.map((a) => a.value));
    assert.equal(new Set(radar.map((a) => a.axis)).size, 8);
  });

  test(`${i}: materials, shipments, suppliers and policies use known risk levels`, () => {
    for (const m of F.getMaterials(i)) {
      assert.ok(RISK.includes(m.supplyRisk), m.id);
      assert.ok(m.concentration >= 0 && m.concentration <= 100, m.id);
      const share = m.topProducers.reduce((s, p) => s + p.share, 0);
      assert.ok(share <= 100.5, `${m.id} producer shares sum to ${share}`);
    }
    for (const s of F.getShipments(i)) assert.ok(RISK.includes(s.risk), s.lane);
    for (const e of F.getSupplierEdges(i)) assert.ok(e.risk === undefined && [1, 2, 3].includes(e.tier), `${e.supplier}->${e.buyer}`);
    for (const p of F.getPolicies(i)) assert.ok(p.title, "policy title");
    assert.equal(F.getEsgProfiles(i).length, 0); // unsourced emissions removed (#96)
    assert.ok(F.getGeoRisks(i).length > 0);
  });

  test(`${i}: derived company views are deterministic and well-formed`, () => {
    for (const c of F.getCompanies(i)) {
      const meta = F.getCompanyMeta(i, c.id);
      assert.deepEqual(F.getCompanyMeta(i, c.id), meta);
      // #82: no invented values — when present they must be well-formed.
      if (meta.exposure) assert.ok(RISK.includes(meta.exposure), c.id);
      if (meta.healthScore !== undefined) assert.ok(meta.healthScore >= 0 && meta.healthScore <= 100, c.id);
    }
    const snap = F.getFinancialsSnapshot(i)[0];
    const owner = F.getCompanies(i).find((c) => c.name.toLowerCase() === snap.company.toLowerCase());
    if (owner) assert.deepEqual(F.getFinancialsTTM(i, owner.id), [], "#84: fixtures never synthesise quarters");
    assert.deepEqual(F.getFinancialsTTM(i, "no-such-company"), []);

    const graph = F.getSupplyGraph(i);
    const nodeIds = new Set(graph.nodes.map((n) => n.id));
    assert.equal(nodeIds.size, graph.nodes.length);
    for (const l of graph.links) assert.ok(nodeIds.has(l.source) && nodeIds.has(l.target) && l.value > 0);

    for (const p of F.getPatents(i)) {
      assert.ok(p.total >= 0 && (p.pending == null || p.pending <= p.total), p.company);
    }
    assert.ok(F.getKpis(i).length > 0);
    assert.ok(F.getNews(i).every((n) => RISK.includes(n.impact)));
    assert.ok(Array.isArray(F.getDeals(i)) && Array.isArray(F.getSuppliers(i)) && Array.isArray(F.getResearch(i)));
    assert.ok(F.getAlerts(i).every((a) => RISK.includes(a.severity)));
    const mi = F.getMarketIntel(i);
    assert.ok(Array.isArray(mi.inventoryRatio) && Array.isArray(mi.leadTimes) && Array.isArray(mi.utilization));
    assert.equal(typeof F.getCompanyMetaMap(i), "object");
  });
}

test("global fixtures: chokepoints and data sources", () => {
  const cps = F.getChokepoints();
  assert.ok(cps.length >= 5);
  for (const c of cps) assert.ok(RISK.includes(c.risk), c.name);
  const sources = F.getDataSources();
  assert.equal(new Set(sources.map((s) => s.name)).size, sources.length);
});
