// Unit tests for the optional access gate (issue #62). Run with `npm test`.
import { test, mock } from "node:test";
import assert from "node:assert/strict";
import crypto from "node:crypto";
import * as fc from "fast-check";
import {
  MAX_SECRET_BYTES, MIN_TOKEN_LENGTH, challenge, checkAccess, exposureWarning, gateEnabled, isLoopbackHost,
  loadAccessConfig, parseBasic, safeEqual,
} from "./access";

const basicHeader = (user: string, pass: string) =>
  `Basic ${Buffer.from(`${user}:${pass}`, "utf8").toString("base64")}`;
const TOKEN = "t0ken-0123456789abcdef";

const BASIC = loadAccessConfig({ HORUS_BASIC_AUTH: "analyst:s3cret:with:colons" });
const BEARER = loadAccessConfig({ HORUS_ACCESS_TOKEN: TOKEN });
const BOTH = loadAccessConfig({ HORUS_BASIC_AUTH: "analyst:pw", HORUS_ACCESS_TOKEN: TOKEN });
const OPEN = loadAccessConfig({});

test("no credentials configured: the app is open and every request passes", () => {
  assert.equal(gateEnabled(OPEN), false);
  assert.equal(checkAccess(null, OPEN), "open");
  assert.equal(checkAccess("Basic Zm9vOmJhcg==", OPEN), "open");
  assert.deepEqual(loadAccessConfig({ HORUS_BASIC_AUTH: "", HORUS_ACCESS_TOKEN: "  " }), OPEN);
});

test("basic: correct credentials are allowed; the password may contain colons", () => {
  assert.equal(checkAccess(basicHeader("analyst", "s3cret:with:colons"), BASIC), "allowed");
  // scheme is case-insensitive, surrounding whitespace ignored (RFC 9110)
  assert.equal(checkAccess(`  bAsIc ${basicHeader("analyst", "s3cret:with:colons").slice(6)} `, BASIC), "allowed");
});

test("basic: wrong user, wrong password, missing or malformed header are denied", () => {
  assert.equal(checkAccess(basicHeader("analyst", "nope"), BASIC), "denied");
  assert.equal(checkAccess(basicHeader("root", "s3cret:with:colons"), BASIC), "denied");
  assert.equal(checkAccess(basicHeader("", ""), BASIC), "denied");
  assert.equal(checkAccess(null, BASIC), "denied");
  assert.equal(checkAccess("", BASIC), "denied");
  assert.equal(checkAccess("Basic", BASIC), "denied");
  assert.equal(checkAccess("Basic not*base64", BASIC), "denied");
  assert.equal(checkAccess(`Basic ${Buffer.from("nocolon").toString("base64")}`, BASIC), "denied");
  assert.equal(checkAccess("Basic a b", BASIC), "denied");
  // a bearer header does not satisfy a Basic-only gate, even with the password as token
  assert.equal(checkAccess("Bearer s3cret:with:colons", BASIC), "denied");
});

test("bearer: exact token allowed, anything else denied", () => {
  assert.equal(checkAccess(`Bearer ${TOKEN}`, BEARER), "allowed");
  assert.equal(checkAccess(`bearer ${TOKEN}`, BEARER), "allowed");
  assert.equal(checkAccess(`Bearer ${TOKEN}x`, BEARER), "denied");
  assert.equal(checkAccess(`Bearer ${TOKEN.slice(1)}`, BEARER), "denied");
  assert.equal(checkAccess(`Token ${TOKEN}`, BEARER), "denied");
  assert.equal(checkAccess(basicHeader("x", TOKEN), BEARER), "denied");
  assert.equal(checkAccess(null, BEARER), "denied");
});

test("both configured: either credential is accepted", () => {
  assert.equal(checkAccess(basicHeader("analyst", "pw"), BOTH), "allowed");
  assert.equal(checkAccess(`Bearer ${TOKEN}`, BOTH), "allowed");
  assert.equal(checkAccess(basicHeader("analyst", TOKEN), BOTH), "denied");
});

test("misconfiguration fails closed: every request is refused", () => {
  for (const env of [
    { HORUS_BASIC_AUTH: "no-colon" },
    { HORUS_BASIC_AUTH: ":password-only" },
    { HORUS_BASIC_AUTH: "user-only:" },
    { HORUS_ACCESS_TOKEN: "x".repeat(MIN_TOKEN_LENGTH - 1) },
    { HORUS_ACCESS_TOKEN: "x".repeat(MAX_SECRET_BYTES + 1) },
    { HORUS_BASIC_AUTH: `user:${"é".repeat(MAX_SECRET_BYTES / 2 + 1)}` }, // limit is in bytes
    { HORUS_BASIC_AUTH: "ok:ok", HORUS_ACCESS_TOKEN: "short" },
  ]) {
    const cfg = loadAccessConfig(env);
    assert.ok(cfg.error, JSON.stringify(env));
    assert.equal(gateEnabled(cfg), true);
    assert.equal(checkAccess(null, cfg), "misconfigured");
    assert.equal(checkAccess(basicHeader("ok", "ok"), cfg), "misconfigured");
  }
});

test("every secret comparison goes through the injected constant-time compare", () => {
  const calls: [string, string][] = [];
  const spy = (a: string, b: string) => { calls.push([a, b]); return safeEqual(a, b); };

  // Wrong user name: the password is still compared (no short-circuit).
  assert.equal(checkAccess(basicHeader("root", "s3cret:with:colons"), BASIC, spy), "denied");
  assert.deepEqual(calls, [["root", "analyst"], ["s3cret:with:colons", "s3cret:with:colons"]]);

  calls.length = 0;
  assert.equal(checkAccess(`Bearer ${TOKEN}`, BEARER, spy), "allowed");
  assert.deepEqual(calls, [[TOKEN, TOKEN]]);

  // A compare that always says "no" denies even the right credentials, so the
  // result really comes from the compare and not from some other === check.
  assert.equal(checkAccess(basicHeader("analyst", "s3cret:with:colons"), BASIC, () => false), "denied");
  assert.equal(checkAccess(`Bearer ${TOKEN}`, BEARER, () => false), "denied");
});

test("the default compare is crypto.timingSafeEqual over fixed-size buffers", (t) => {
  const tse = t.mock.method(crypto, "timingSafeEqual");
  assert.equal(checkAccess(`Bearer ${TOKEN}`, BEARER), "allowed");
  assert.equal(checkAccess(`Bearer short`, BEARER), "denied"); // different length still compared
  assert.equal(checkAccess(`Bearer ${TOKEN}\0`, BEARER), "denied"); // equal after padding, lengths differ
  assert.equal(tse.mock.callCount(), 3);
  for (const call of tse.mock.calls) {
    const [a, b] = call.arguments as [Buffer, Buffer];
    assert.equal(a.length, MAX_SECRET_BYTES);
    assert.equal(b.length, MAX_SECRET_BYTES);
  }
  mock.restoreAll();
});

test("a guess longer than the limit is refused without comparing", () => {
  assert.equal(safeEqual("x".repeat(MAX_SECRET_BYTES + 1), "x".repeat(MAX_SECRET_BYTES + 1)), false);
  assert.equal(checkAccess(`Bearer ${"x".repeat(5000)}`, BEARER), "denied");
});

test("safeEqual agrees with === on strings within the limit", async () => {
  const s = fc.string({ maxLength: 64 });
  await fc.assert(fc.property(s, s, (a, b) => safeEqual(a, b) === (a === b)));
  await fc.assert(fc.property(s, (a) => safeEqual(a, a)));
  await fc.assert(fc.property(s, s, (a, b) => safeEqual(a, a + b) === (b === "")));
});

test("parseBasic decodes UTF-8 and rejects non-base64", () => {
  assert.deepEqual(parseBasic(Buffer.from("用户:pässword").toString("base64")), { user: "用户", password: "pässword" });
  assert.equal(parseBasic("%%%"), null);
  assert.equal(parseBasic(Buffer.from("x").toString("base64")), null);
});

test("challenge prompts browsers for Basic when configured, else Bearer", () => {
  assert.match(challenge(BASIC), /^Basic realm="HORUS"/);
  assert.match(challenge(BOTH), /^Basic /);
  assert.match(challenge(BEARER), /^Bearer realm="HORUS"/);
});

test("isLoopbackHost recognises loopback names and addresses, with or without port", () => {
  for (const h of ["localhost", "LOCALHOST:4444", "127.0.0.1", "127.0.0.1:4444", "127.8.9.10", "[::1]", "[::1]:4444", "::1", "app.localhost:3000"]) {
    assert.equal(isLoopbackHost(h), true, h);
  }
  for (const h of ["0.0.0.0", "0.0.0.0:4444", "192.168.1.20:4444", "horus.example.com", "[::]", "[fe80::1]:4444", "127.0.0.1.evil.com", "", null, undefined]) {
    assert.equal(isLoopbackHost(h), false, String(h));
  }
});

test("exposureWarning fires only when open and not on loopback", () => {
  assert.equal(exposureWarning(OPEN, "127.0.0.1", "it listens on"), null);
  assert.equal(exposureWarning(OPEN, null, "it listens on"), null);
  assert.equal(exposureWarning(BASIC, "0.0.0.0", "it listens on"), null);
  const w = exposureWarning(OPEN, "0.0.0.0", "it listens on");
  assert.ok(w && w.includes("0.0.0.0") && w.includes("HORUS_BASIC_AUTH"));
});
