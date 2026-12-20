// Redis read-through over Postgres for one dataset payload. Kept free of
// `server-only` and of real clients so it can be unit-tested with fakes;
// src/lib/db.ts wires it to the pg Pool and ioredis client.

/** Minimal client shapes the reader needs; the real ioredis client and pg Pool satisfy them. */
export interface CacheClient {
  get(key: string): Promise<string | null>;
  set(key: string, value: string, mode: "EX", seconds: number): Promise<unknown>;
}
export interface SqlClient {
  query<R>(text: string, params: unknown[]): Promise<{ rowCount: number | null; rows: R[] }>;
}

/** Redis key for a dataset; the ETL's warm.py writes the same shape. */
export const datasetKey = (industry: string, dataset: string) => `scr:${industry}:${dataset}`;

/**
 * Hit the cache first; on a miss read Postgres (bound parameters only) and
 * re-warm the cache with `ttl` seconds. Returns `fallback` when the row is absent.
 * The cache is optional: if it is down, slow or holds something unreadable, the
 * answer comes from Postgres (#127). The client reports its own connection errors.
 */
export async function readDatasetWith<T>(
  cache: CacheClient, sql: SqlClient, ttl: number,
  industry: string, dataset: string, fallback: T,
): Promise<T> {
  const key = datasetKey(industry, dataset);
  try {
    const cached = await cache.get(key);
    if (cached !== null) return JSON.parse(cached) as T;
  } catch {
    // fall through to Postgres
  }

  const res = await sql.query<{ payload: T }>(
    "select payload from industry_dataset where industry=$1 and dataset=$2",
    [industry, dataset],
  );
  if (!res.rowCount) return fallback;

  const payload = res.rows[0].payload;
  try {
    await cache.set(key, JSON.stringify(payload), "EX", ttl);
  } catch {
    // not cached this time; the payload is still good
  }
  return payload;
}
