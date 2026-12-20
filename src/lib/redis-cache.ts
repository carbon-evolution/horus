import Redis from "ioredis";

/**
 * Redis client for a cache the app can do without (#127). With ioredis's defaults
 * a page waited over a minute when Redis was down: commands are queued while
 * disconnected and retried 20 times. Here a command fails at once when there is no
 * connection and after `commandTimeout` when Redis hangs, so the caller can go to
 * Postgres. Reconnecting in the background is left on (ioredis's default).
 */
export function createRedisCache(url: string): Redis {
  const redis = new Redis(url, {
    enableOfflineQueue: false,
    maxRetriesPerRequest: 0,
    connectTimeout: 2000,
    commandTimeout: 500,
  });
  // One line when the cache goes away, not one per reconnect attempt.
  let reported = false;
  redis.on("error", (err: Error) => {
    if (!reported) console.warn(`[horus] Redis unavailable, reading from Postgres: ${err.message}`);
    reported = true;
  });
  redis.on("ready", () => {
    if (reported) console.warn("[horus] Redis is back");
    reported = false;
  });
  return redis;
}
