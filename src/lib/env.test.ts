// Required settings fail with a message that names the variable (issue #61).
import { test } from "node:test";
import assert from "node:assert/strict";
import { MissingEnvError, cacheTtl, requireEnv } from "./env";

test("requireEnv returns the trimmed value", () => {
  assert.equal(requireEnv("DATABASE_URL", { DATABASE_URL: " postgresql://u:p@h/db " }), "postgresql://u:p@h/db");
});

test("requireEnv throws MissingEnvError naming the variable when unset or blank", () => {
  for (const env of [{}, { REDIS_URL: "" }, { REDIS_URL: "   " }]) {
    assert.throws(
      () => requireEnv("REDIS_URL", env),
      (e: unknown) => e instanceof MissingEnvError && e.variable === "REDIS_URL" && /REDIS_URL is not set.*\.env\.example/.test(e.message),
    );
  }
});

test("cacheTtl defaults to a day and rejects non-positive or fractional values", () => {
  assert.equal(cacheTtl({}), 86400);
  assert.equal(cacheTtl({ CACHE_TTL: "" }), 86400);
  assert.equal(cacheTtl({ CACHE_TTL: "60" }), 60);
  for (const bad of ["0", "-5", "1.5", "abc", "1e400"]) assert.throws(() => cacheTtl({ CACHE_TTL: bad }), /CACHE_TTL/, bad);
});
