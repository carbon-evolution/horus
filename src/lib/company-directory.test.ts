import { test } from "node:test";
import assert from "node:assert/strict";
import { resolveCompany, type DirectoryEntry } from "./company-directory";

const dir: DirectoryEntry[] = [
  { name: "NVIDIA", id: "nvidia", industry: "semiconductor" },
  { name: "NVIDIA", id: "nvidia", industry: "ai" },
  { name: "Microsoft", id: "microsoft", industry: "ai" },
];

test("prefers the current industry", () => {
  assert.deepEqual(resolveCompany("nvidia", "ai", dir), { href: "/ai/companies/nvidia", industry: "ai", crossIndustry: false });
});

test("links a company tracked under another industry", () => {
  assert.deepEqual(resolveCompany(" Microsoft ", "semiconductor", dir),
    { href: "/ai/companies/microsoft", industry: "ai", crossIndustry: true });
});

test("untracked or empty names do not link", () => {
  assert.equal(resolveCompany("Wistron", "semiconductor", dir), null);
  assert.equal(resolveCompany("  ", "semiconductor", dir), null);
});
