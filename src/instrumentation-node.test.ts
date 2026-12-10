import { test } from "node:test";
import assert from "node:assert/strict";
import { startupChecks } from "./instrumentation-node";

test("startup checks warn only for an open, non-loopback bind or a bad gate", () => {
  assert.deepEqual(startupChecks({}), []);
  assert.deepEqual(startupChecks({ HORUS_HOST: "127.0.0.1" }), []);
  assert.deepEqual(startupChecks({ HORUS_HOST: "0.0.0.0", HORUS_ACCESS_TOKEN: "x".repeat(20) }), []);
  assert.match(startupChecks({ HORUS_HOST: "0.0.0.0" }).join("\n"), /no access gate but it listens on 0\.0\.0\.0/);
  assert.match(startupChecks({ HORUS_BASIC_AUTH: "broken" }).join("\n"), /misconfigured/);
});
