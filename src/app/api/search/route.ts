import { NextRequest, NextResponse } from "next/server";
import {
  getCompanies, getMaterials, getChokepoints, getShipments, getMaterialLanes, getFinancialsSnapshot,
} from "@/lib/provider";
import { parseSearchParams, searchGroups } from "@/lib/search";

export const dynamic = "force-dynamic";

// Validation and matching live in src/lib/search.ts (issue #64). Bad input is a
// 400 with an empty `groups`, so the client's `data.groups ?? []` still works.
export async function GET(req: NextRequest) {
  const parsed = parseSearchParams(new URL(req.url).searchParams);
  if (!parsed.ok) return NextResponse.json({ groups: [], error: parsed.error }, { status: parsed.status });
  const { industry, q } = parsed;
  if (q.length < 1) return NextResponse.json({ groups: [] });

  const [companies, materials, chokepoints, shipments, lanes, financials] = await Promise.all([
    getCompanies(industry), getMaterials(industry), getChokepoints(),
    getShipments(industry), getMaterialLanes(industry), getFinancialsSnapshot(industry),
  ]);

  return NextResponse.json({ groups: searchGroups(industry, q, { companies, materials, chokepoints, shipments, lanes, financials }) });
}
