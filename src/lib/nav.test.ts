// The sidebar tree and logo tables must point at things that exist.
import { test } from "node:test";
import assert from "node:assert/strict";
import { existsSync } from "node:fs";
import { join } from "node:path";
import { DATA_SOURCES, NAV } from "./nav";
import { SOURCES } from "./data-analytics";
import { COMPANY_DOMAIN, DOMAIN_BY_NAME, LOCAL_LOGO, SIMPLE_ICON } from "./company-domains";
import { getCompanies } from "./fixtures";
import { INDUSTRIES } from "./types";

const ROOT = join(__dirname, "..", "..");
const pageFor = (href: string) => join(ROOT, "src", "app", "[industry]", href === "/" ? "" : href.slice(1), "page.tsx");

test("every sidebar link resolves to a page under src/app/[industry]", () => {
  const hrefs = NAV.flatMap((g) => [...(g.href ? [g.href] : []), ...(g.children ?? []).map((c) => c.href)]);
  assert.ok(hrefs.length >= 20);
  assert.equal(new Set(hrefs).size, hrefs.length, "duplicate sidebar link");
  for (const h of hrefs) {
    assert.match(h, /^\/[a-z0-9\-/]*$/, h);
    assert.ok(existsSync(pageFor(h)), `no page for ${h}`);
  }
});

test("DATA_SOURCES lists only connected feeds, no duplicates; the page list is computed by the ETL", () => {
  assert.equal(new Set(DATA_SOURCES).size, DATA_SOURCES.length);
  assert.ok(!DATA_SOURCES.some((n) => /statista/i.test(n)), "Statista is not a connected feed");
  assert.equal(SOURCES.length, 0); // filled by etl/sources/registry.py (#98)
});

test("every tracked company has a logo domain; local logos exist on disk", () => {
  for (const i of INDUSTRIES) {
    for (const c of getCompanies(i)) assert.ok(COMPANY_DOMAIN[c.id], `${i}/${c.id} has no COMPANY_DOMAIN`);
  }
  for (const [id, path] of Object.entries(LOCAL_LOGO)) {
    assert.ok(id in COMPANY_DOMAIN, id);
    assert.ok(existsSync(join(ROOT, "public", path)), path);
  }
  for (const id of Object.keys(SIMPLE_ICON)) assert.ok(id in COMPANY_DOMAIN, id);
  for (const d of [...Object.values(COMPANY_DOMAIN), ...Object.values(DOMAIN_BY_NAME)]) {
    assert.match(d, /^[a-z0-9-]+(\.[a-z0-9-]+)+$/, d); // bare host, no scheme or path
  }
});
