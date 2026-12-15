// Company name → its detail page, across industries (#76). A supplier or
// customer may be tracked under a different Industry Focus than the page being
// viewed (Microsoft is AI, NVIDIA's customer on a semiconductor page): prefer
// the current industry, else link to the company's own industry.
import type { Industry } from "@/lib/types";

export interface DirectoryEntry {
  name: string;
  id: string;
  industry: Industry;
}

export interface ResolvedCompany {
  href: string;
  industry: Industry;
  crossIndustry: boolean;
}

export function resolveCompany(name: string, current: Industry, directory: DirectoryEntry[]): ResolvedCompany | null {
  const key = name.trim().toLowerCase();
  if (!key) return null;
  const hits = directory.filter((d) => d.name.trim().toLowerCase() === key);
  const hit = hits.find((d) => d.industry === current) ?? hits[0];
  if (!hit) return null;
  return { href: `/${hit.industry}/companies/${hit.id}`, industry: hit.industry, crossIndustry: hit.industry !== current };
}
