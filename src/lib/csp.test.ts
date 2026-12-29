// Unit tests for the page CSP builder (issue #59). Run with `npm test`.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as fc from "fast-check";
import { API_CSP, buildCsp, isHttpsRequest, makeNonce, wantsPageCsp } from "./csp";

const PROD = { dev: false, https: true };
const DEV = { dev: true, https: false };

/** Map of directive name -> its source list. */
function parse(csp: string): Map<string, string[]> {
  const m = new Map<string, string[]>();
  for (const d of csp.split(";").map((s) => s.trim()).filter(Boolean)) {
    const [name, ...values] = d.split(/\s+/);
    assert.ok(!m.has(name), `duplicate directive ${name}`);
    m.set(name, values);
  }
  return m;
}

test("production policy allows scripts only by nonce, never inline or eval", () => {
  const p = parse(buildCsp("abc123==", PROD));
  assert.deepEqual(p.get("script-src"), ["'self'", "'nonce-abc123=='", "'strict-dynamic'"]);
  assert.deepEqual(p.get("script-src-attr"), ["'none'"]);
  assert.deepEqual(p.get("object-src"), ["'none'"]);
  assert.deepEqual(p.get("base-uri"), ["'self'"]);
  assert.deepEqual(p.get("form-action"), ["'self'"]);
  assert.deepEqual(p.get("frame-ancestors"), ["'none'"]);
  assert.deepEqual(p.get("connect-src"), ["'self'"]);
  assert.ok(p.has("upgrade-insecure-requests"));
});

test("no directive allows a wildcard scheme or host, or eval in production", () => {
  const csp = buildCsp("n0nce", PROD);
  for (const [name, values] of parse(csp)) {
    for (const v of values) {
      assert.ok(!["*", "https:", "http:", "ws:", "wss:", "'unsafe-eval'"].includes(v), `${name} allows ${v}`);
    }
  }
});

test("style-src carries no nonce, so its 'unsafe-inline' still applies to library <style> tags", () => {
  const p = parse(buildCsp("n0nce", PROD));
  assert.ok(!p.get("style-src")!.some((v) => v.startsWith("'nonce-")));
  assert.ok(!p.has("style-src-elem"));
});

test("img-src allows only self, data: and the logo providers", () => {
  const p = parse(buildCsp("n0nce", PROD));
  assert.deepEqual(p.get("img-src"), [
    "'self'", "data:", "https://cdn.simpleicons.org", "https://www.google.com", "https://*.gstatic.com",
  ]);
});

test("development adds 'unsafe-eval' and the HMR websocket only", () => {
  const dev = parse(buildCsp("n0nce", DEV));
  const prod = parse(buildCsp("n0nce", PROD));
  assert.deepEqual(dev.get("script-src"), [...prod.get("script-src")!, "'unsafe-eval'"]);
  assert.deepEqual(dev.get("connect-src"), ["'self'", "ws:", "wss:"]);
});

test("upgrade-insecure-requests only for HTTPS requests (plain http on a LAN host would break)", () => {
  assert.ok(parse(buildCsp("n0nce", { dev: false, https: true })).has("upgrade-insecure-requests"));
  assert.ok(!parse(buildCsp("n0nce", { dev: false, https: false })).has("upgrade-insecure-requests"));
});

test("isHttpsRequest trusts the URL scheme or the first X-Forwarded-Proto hop", () => {
  assert.equal(isHttpsRequest("https:", null), true);
  assert.equal(isHttpsRequest("http:", null), false);
  assert.equal(isHttpsRequest("http:", "https"), true);
  assert.equal(isHttpsRequest("http:", "HTTPS, http"), true);
  assert.equal(isHttpsRequest("http:", "http, https"), false);
  assert.equal(isHttpsRequest("http:", ""), false);
});

test("the nonce cannot inject directives", () => {
  for (const bad of ["a; script-src *", "a' 'unsafe-inline", "", "a b"]) {
    assert.throws(() => buildCsp(bad, PROD));
  }
});

test("makeNonce returns 128 random bits of base64, fresh each call", async () => {
  await fc.assert(
    fc.property(fc.constant(null), () => {
      const n = makeNonce();
      assert.match(n, /^[A-Za-z0-9+/]{22}==$/);
      assert.equal(atob(n).length, 16);
      assert.doesNotThrow(() => buildCsp(n, PROD));
    }),
    { numRuns: 200 },
  );
  const seen = new Set(Array.from({ length: 1000 }, makeNonce));
  assert.equal(seen.size, 1000);
});

test("API responses may not load, run or frame anything", () => {
  const p = parse(API_CSP);
  assert.deepEqual(p.get("default-src"), ["'none'"]);
  assert.deepEqual(p.get("frame-ancestors"), ["'none'"]);
  assert.deepEqual(p.get("base-uri"), ["'none'"]);
});

test("wantsPageCsp: pages yes; API, static files and prefetches no", () => {
  const none = () => null;
  const hdr = (h: Record<string, string>) => (n: string) => h[n] ?? null;
  for (const p of ["/", "/semiconductor", "/ai/companies/openai", "/battery/risk/radar", "/apiary"]) {
    assert.equal(wantsPageCsp(p, none), true, p);
  }
  for (const p of ["/api", "/api/search", "/_next/static/chunks/a.js", "/_next/image", "/logos/tsmc.png", "/favicon.ico", "/x.SVG"]) {
    assert.equal(wantsPageCsp(p, none), false, p);
  }
  assert.equal(wantsPageCsp("/ai", hdr({ "next-router-prefetch": "1" })), false);
  assert.equal(wantsPageCsp("/ai", hdr({ purpose: "prefetch" })), false);
  assert.equal(wantsPageCsp("/ai", hdr({ purpose: "other" })), true);
});
