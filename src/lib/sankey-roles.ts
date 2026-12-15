import type { SankeyData } from "@/lib/types";

export type SankeyRole = "origin" | "material" | "dest";

// Column of each node in a material flow. Three columns (origin → material →
// destination): materials are the nodes with links both in and out. The
// country flow now has two columns (producer → material, #97, no invented
// destinations), so when no node sits in the middle the link ends are the
// materials. Isolated nodes count as origins.
export function sankeyRoles(data: SankeyData): (i: number) => SankeyRole {
  const hasIn = new Set<number>(), hasOut = new Set<number>();
  for (const l of data.links) { hasOut.add(l.source); hasIn.add(l.target); }
  const threeCol = [...hasIn].some((i) => hasOut.has(i));
  return (i) => {
    if (threeCol) return hasIn.has(i) && hasOut.has(i) ? "material" : hasIn.has(i) ? "dest" : "origin";
    return hasIn.has(i) ? "material" : "origin";
  };
}
