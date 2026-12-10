// End-to-end behaviour of the proxy (access gate + page CSP) on real NextRequest
// objects, without a server.
import { test } from "node:test";
import assert from "node:assert/strict";
import { NextRequest } from "next/server";
import { handleRequest, config } from "./proxy";
import { loadAccessConfig } from "./lib/access";

const OPEN = loadAccessConfig({});
const GATED = loadAccessConfig({ HORUS_BASIC_AUTH: "analyst:pw", HORUS_ACCESS_TOKEN: "tok-0123456789abcdef" });
const BAD = loadAccessConfig({ HORUS_BASIC_AUTH: "nocolon" });
const req = (path: string, headers: Record<string, string> = {}) =>
  new NextRequest(new URL(path, "http://127.0.0.1:4444"), { headers: { host: "127.0.0.1:4444", ...headers } });
const basic = `Basic ${Buffer.from("analyst:pw").toString("base64")}`;

test("matcher covers every path, with no header exemptions", () => {
  assert.deepEqual(config.matcher, ["/:path*"]);
});

test("gate on: pages, /api, assets and prefetches without credentials get 401 + challenge", () => {
  for (const [path, h] of [
    ["/semiconductor", {}], ["/api/search?industry=ai&q=x", {}], ["/_next/static/chunks/app.js", {}],
    ["/logos/tsmc.png", {}], ["/ai", { "next-router-prefetch": "1" }], ["/ai", { purpose: "prefetch" }],
  ] as [string, Record<string, string>][]) {
    const res = handleRequest(req(path, h), GATED);
    assert.equal(res.status, 401, path);
    assert.match(res.headers.get("www-authenticate") ?? "", /^Basic realm="HORUS"/);
    assert.equal(res.headers.get("cache-control"), "no-store");
  }
  assert.equal(handleRequest(req("/ai", { authorization: `Basic ${Buffer.from("analyst:nope").toString("base64")}` }), GATED).status, 401);
});

test("gate on: valid Basic or Bearer passes through with the page CSP", () => {
  for (const authorization of [basic, "Bearer tok-0123456789abcdef"]) {
    const res = handleRequest(req("/ai/risk/radar", { authorization }), GATED);
    assert.equal(res.status, 200);
    assert.match(res.headers.get("content-security-policy") ?? "", /script-src 'self' 'nonce-[A-Za-z0-9+/=]+' 'strict-dynamic'/);
  }
});

test("API, assets and prefetches pass without the page CSP (next.config.ts handles /api)", () => {
  for (const [path, h] of [["/api/search", {}], ["/favicon.ico", {}], ["/ai", { "next-router-prefetch": "1" }]] as [string, Record<string, string>][]) {
    const res = handleRequest(req(path, { authorization: basic, ...h }), GATED);
    assert.equal(res.status, 200, path);
    assert.equal(res.headers.get("content-security-policy"), null, path);
  }
});

test("gate off: requests pass and pages get a fresh nonce each time", () => {
  const a = handleRequest(req("/ai"), OPEN).headers.get("content-security-policy");
  const b = handleRequest(req("/ai"), OPEN).headers.get("content-security-policy");
  assert.ok(a && b && a !== b);
});

test("misconfigured gate refuses everything with 500", () => {
  assert.equal(handleRequest(req("/ai", { authorization: basic }), BAD).status, 500);
  assert.equal(handleRequest(req("/api/search"), BAD).status, 500);
});
