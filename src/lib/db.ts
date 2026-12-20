import "server-only";
import { Pool } from "pg";
import type Redis from "ioredis";
import { cacheTtl, requireEnv } from "@/lib/env";
import { createRedisCache } from "@/lib/redis-cache";
import { readDatasetWith, type SqlClient } from "@/lib/dataset-reader";

// Singletons survive Next dev HMR by hanging off globalThis. Created on first
// use, not at import, so `next build` needs no database settings and a missing
// DATABASE_URL / REDIS_URL fails the first request with a clear message.
const g = globalThis as unknown as { _pgPool?: Pool; _redis?: Redis };

function pool(): Pool {
  return g._pgPool ?? (g._pgPool = new Pool({ connectionString: requireEnv("DATABASE_URL") }));
}
function redis(): Redis {
  return g._redis ?? (g._redis = createRedisCache(requireEnv("REDIS_URL")));
}

/**
 * Read one dataset payload as its parsed JSON. Redis read-through: hit Redis
 * first (key `scr:{industry}:{dataset}`), fall back to Postgres and re-warm.
 * Returns `fallback` when the row is absent.
 */
export async function readDataset<T>(industry: string, dataset: string, fallback: T): Promise<T> {
  return readDatasetWith<T>(redis(), pool() as unknown as SqlClient, cacheTtl(), industry, dataset, fallback);
}
