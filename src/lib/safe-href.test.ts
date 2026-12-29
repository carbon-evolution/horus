// Feed-supplied link targets (issue #64): only app paths and https: URLs survive.
import { test } from "node:test";
import assert from "node:assert/strict";
import * as fc from "fast-check";
import { safeHref } from "./safe-href";

test("app-relative paths and https URLs pass", () => {
  assert.equal(safeHref("/semiconductor/companies/tsmc"), "/semiconductor/companies/tsmc");
  assert.equal(safeHref("/risk/policies?x=1#y"), "/risk/policies?x=1#y");
  assert.equal(safeHref("https://www.sec.gov/Archives/edgar/data/1/2.htm"), "https://www.sec.gov/Archives/edgar/data/1/2.htm");
  assert.equal(safeHref("  https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1  "), "https://dart.fss.or.kr/dsaf001/main.do?rcpNo=1");
});

test("script, data, plain-http, protocol-relative and credential URLs are dropped", () => {
  for (const bad of [
    "javascript:alert(1)", "JaVaScRiPt:alert(1)", " javascript:alert(1)", "java\tscript:alert(1)",
    "data:text/html,<script>alert(1)</script>", "vbscript:x", "file:///etc/passwd",
    "http://www.sec.gov/x", "//evil.example/x", "/\\evil.example/x", "\\\\evil.example",
    "https://user:pw@evil.example/", "relative/path", "", "   ", "https://", null, undefined, 42, {},
  ]) {
    assert.equal(safeHref(bad), null, String(bad));
  }
});

test("whatever goes in, the output is null, a single-slash path or https:", async () => {
  await fc.assert(fc.property(fc.oneof(fc.string(), fc.webUrl(), fc.constantFrom("javascript:", "data:", "//", "/\\")), (s) => {
    const out = safeHref(s);
    if (out === null) return;
    assert.ok((out.startsWith("/") && !out.startsWith("//")) || out.startsWith("https://"), out);
    assert.ok(!out.includes("\\"));
  }));
});
