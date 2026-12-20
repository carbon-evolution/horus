// Redis read-through behaviour of readDatasetWith, with in-memory fakes.
import { test } from "node:test";
import assert from "node:assert/strict";
import { datasetKey, readDatasetWith, type CacheClient, type SqlClient } from "./dataset-reader";

function fakes(rows: Record<string, unknown>) {
  const store = new Map<string, string>();
  const sets: { key: string; ttl: number }[] = [];
  const queries: { text: string; params: unknown[] }[] = [];
  const cache: CacheClient = {
    async get(k) { return store.get(k) ?? null; },
    async set(k, v, _mode, ttl) { store.set(k, v); sets.push({ key: k, ttl }); return "OK"; },
  };
  const sql: SqlClient = {
    async query<R>(text: string, params: unknown[]) {
      queries.push({ text, params });
      const hit = rows[`${params[0]}/${params[1]}`];
      return hit === undefined ? { rowCount: 0, rows: [] as R[] } : { rowCount: 1, rows: [{ payload: hit } as R] };
    },
  };
  return { store, sets, queries, cache, sql };
}

test("cache hit returns the parsed payload without touching Postgres", async () => {
  const f = fakes({});
  f.store.set("scr:ai:kpis", JSON.stringify([{ label: "x" }]));
  assert.deepEqual(await readDatasetWith(f.cache, f.sql, 60, "ai", "kpis", []), [{ label: "x" }]);
  assert.equal(f.queries.length, 0);
});

test("cache miss reads Postgres with bound parameters and re-warms with the TTL", async () => {
  const f = fakes({ "battery/news": [{ id: 1 }] });
  assert.deepEqual(await readDatasetWith(f.cache, f.sql, 123, "battery", "news", []), [{ id: 1 }]);
  assert.equal(f.queries.length, 1);
  assert.match(f.queries[0].text, /where industry=\$1 and dataset=\$2/);
  assert.deepEqual(f.queries[0].params, ["battery", "news"]);
  assert.deepEqual(f.sets, [{ key: "scr:battery:news", ttl: 123 }]);
  // second read is served from the cache
  await readDatasetWith(f.cache, f.sql, 123, "battery", "news", []);
  assert.equal(f.queries.length, 1);
});

test("absent row returns the fallback and caches nothing", async () => {
  const f = fakes({});
  const fallback = { nodes: [], links: [] };
  assert.equal(await readDatasetWith(f.cache, f.sql, 60, "ai", "sankey", fallback), fallback);
  assert.equal(f.sets.length, 0);
});

test("hostile identifiers stay data: they only appear in the key and the bound parameters", async () => {
  const f = fakes({});
  const evil = "x'; drop table industry_dataset; --";
  await readDatasetWith(f.cache, f.sql, 60, evil, "kpis", null);
  assert.ok(!f.queries[0].text.includes(evil));
  assert.deepEqual(f.queries[0].params, [evil, "kpis"]);
  assert.equal(datasetKey("ai", "kpis"), "scr:ai:kpis");
});

// Redis is only a cache: whatever it does, a healthy Postgres must still answer (#127).
const down = async () => { throw new Error("connect ECONNREFUSED"); };

test("a cache that is down falls back to Postgres", async () => {
  const f = fakes({ "ai/kpis": [1] });
  assert.deepEqual(await readDatasetWith({ get: down, set: down }, f.sql, 60, "ai", "kpis", []), [1]);
});

test("a failed cache write does not fail the read", async () => {
  const f = fakes({ "ai/kpis": [1] });
  assert.deepEqual(await readDatasetWith({ ...f.cache, set: down }, f.sql, 60, "ai", "kpis", []), [1]);
});

test("an unreadable cached value is replaced from Postgres", async () => {
  const f = fakes({ "ai/kpis": [1] });
  f.store.set("scr:ai:kpis", '{"cut off');
  assert.deepEqual(await readDatasetWith(f.cache, f.sql, 60, "ai", "kpis", []), [1]);
  assert.equal(f.store.get("scr:ai:kpis"), "[1]");
});

test("a Postgres error is still reported", async () => {
  const f = fakes({});
  await assert.rejects(() => readDatasetWith(f.cache, { query: down }, 60, "ai", "kpis", []), /ECONNREFUSED/);
});
