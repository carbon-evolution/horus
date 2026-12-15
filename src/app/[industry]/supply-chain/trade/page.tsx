import { TradeView } from "@/components/supply/TradeView";
import { getSankey, getShipments, getSupplierMaterialSankey, getMaterialLanes, getUsTrade, getSupplierEdges } from "@/lib/provider";
import type { Industry } from "@/lib/types";

export default async function Page({ params }: { params: Promise<{ industry: Industry }> }) {
  const { industry } = await params;
  const [sankey, shipments, companySankey, materialLanes, usTrade, edges] = await Promise.all([
    getSankey(industry),
    getShipments(industry),
    getSupplierMaterialSankey(industry),
    getMaterialLanes(industry),
    getUsTrade(industry),
    getSupplierEdges(industry),
  ]);
  return <TradeView sankey={sankey} shipments={shipments} companySankey={companySankey} materialLanes={materialLanes} usTrade={usTrade} edges={edges} />;
}
