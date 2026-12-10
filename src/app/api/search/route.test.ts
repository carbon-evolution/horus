// GET /api/search over in-memory Redis (no services). See provider.test.ts for
// why the clients live on globalThis and why tests run with react-server.
import { test } from "node:test";
import assert from "node:assert/strict";
import { NextRequest } from "next/server";
import { GET } from "./route";
import { getCompanies } from "../../../lib/fixtures";

let reads = 0;
const g = globalThis as Record<string, unknown>;
g._redis = {
  async get(k: string) {
    reads++;
    return k === "scr:semiconductor:companies" ? JSON.stringify(getCompanies("semiconductor")) : "[]";
  },
  async set() { return "OK"; },
};
g._pgPool = { async query() { throw new Error("cache should answer"); } };

const call = async (qs: string) => {
  const res = await GET(new NextRequest(`http://127.0.0.1:4444/api/search?${qs}`));
  return { status: res.status, body: await res.json() };
};

test("valid query returns grouped hits", async () => {
  const { status, body } = await call("industry=semiconductor&q=TSMC");
  assert.equal(status, 200);
  assert.equal(body.groups[0].name, "Companies");
  assert.equal(body.groups[0].items[0].href, "/semiconductor/companies/tsmc");
});

test("bad input is a 400 with empty groups and loads no data", async () => {
  reads = 0;
  for (const qs of ["industry=nope&q=tsmc", `industry=ai&q=${"x".repeat(65)}`, "q=tsmc"]) {
    const { status, body } = await call(qs);
    assert.equal(status, 400, qs);
    assert.deepEqual(body.groups, []);
    assert.equal(typeof body.error, "string");
  }
  assert.equal(reads, 0);
});

test("empty query is 200 with no groups and loads no data", async () => {
  reads = 0;
  const { status, body } = await call("industry=ai&q=%20%20");
  assert.equal(status, 200);
  assert.deepEqual(body, { groups: [] });
  assert.equal(reads, 0);
});
