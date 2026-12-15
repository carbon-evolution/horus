import { SuppliersView } from "@/components/supply/SuppliersView";
import { getFilingRelationships, getSupplierEdges, getSupplierProfiles } from "@/lib/provider";
import type { Industry } from "@/lib/types";

export default async function Page({ params }: { params: Promise<{ industry: Industry }> }) {
  const { industry } = await params;
  const [edges, profiles, filings] = await Promise.all([
    getSupplierEdges(industry),
    getSupplierProfiles(industry),
    getFilingRelationships(industry),
  ]);
  return <SuppliersView edges={edges} profiles={profiles} filings={filings} />;
}
