"use client";
import { useState } from "react";
import { useIndustry } from "@/lib/industry-context";
import { INDUSTRY_LABEL, type ShipMode, type SankeyData, type TradeShipment, type UsTradeCountry, type SupplierEdge } from "@/lib/types";
import { safeHref } from "@/lib/safe-href";
import { chokepointsForLane } from "@/lib/maritime";
import { sankeyRoles } from "@/lib/sankey-roles";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { StatTile } from "@/components/ui/StatTile";
import { RiskBadge } from "@/components/ui/RiskBadge";
import { RawMaterialsSankey } from "@/components/dashboard/RawMaterialsSankey";
import { Icon } from "@/components/Icon";
import { UsTradePanel } from "@/components/supply/UsTradePanel";

const MODE_ICON: Record<ShipMode, string> = { sea: "Ship", air: "Plane", rail: "Train" };

// Derive headline trade metrics from the real sankey + shipment data.
function tradeStats(sankey: SankeyData, shipments: TradeShipment[]) {
  const role = sankeyRoles(sankey);
  const isMaterial = (i: number) => role(i) === "material";
  const materialCount = sankey.nodes.filter((_, i) => isMaterial(i)).length;

  // Strongest single-country dependency across materials (its supply share).
  let topDep = { material: "—", country: "—", share: 0 };
  for (let m = 0; m < sankey.nodes.length; m++) {
    if (!isMaterial(m)) continue;
    const inbound = sankey.links.filter((l) => l.target === m);
    const inTotal = inbound.reduce((s, l) => s + l.value, 0) || 1;
    for (const l of inbound) {
      // Producer share of supply when the band is a traded amount (#112): the
      // share of recorded trade reads 100% whenever other producers have no rows.
      const share = l.share != null ? l.share / 100 : l.value / inTotal;
      if (share > topDep.share) topDep = { material: sankey.nodes[m].name.trim(), country: sankey.nodes[l.source].name.trim(), share };
    }
  }
  const highRisk = shipments.filter((s) => s.risk === "high").length;
  return { materialCount, topDep, highRisk, lanes: shipments.length };
}

const EDGE_STATUS: Record<string, { label: string; color: string }> = {
  "named in filing": { label: "Named in filing", color: "var(--pos)" },
  "not named in filings": { label: "Not named in filings", color: "var(--risk-medium, #f59e0b)" },
  "no SEC filer": { label: "No SEC filer", color: "var(--text-faint)" },
  "check failed": { label: "Check failed", color: "var(--text-faint)" },
};

// Which curated company links an annual report confirms (#110).
function EdgeEvidenceList({ edges }: { edges: SupplierEdge[] }) {
  if (!edges.length) return null;
  const named = edges.filter((e) => e.verification?.status === "named in filing").length;
  return (
    <div className="mt-3">
      <div className="mb-1 text-[11px] text-[var(--text-dim)]">
        Links are curated. {named} of {edges.length} are named in a 10-K / 20-F of one of the two companies (SEC EDGAR full-text search); a mention confirms the companies deal with each other, not the volume.
      </div>
      <table className="w-full text-[12px]">
        <tbody>
          {edges.map((e, i) => {
            const v = e.verification;
            const st = EDGE_STATUS[v?.status ?? ""] ?? { label: "Not checked", color: "var(--text-faint)" };
            return (
              <tr key={i} className="border-t border-[var(--panel-border)]">
                <td className="py-1 pr-3">{e.supplier} <span className="text-[var(--text-faint)]">→</span> {e.buyer}</td>
                <td className="py-1 pr-3 text-[var(--text-dim)]">{e.material}</td>
                <td className="py-1 pr-3 whitespace-nowrap" style={{ color: st.color }}>{st.label}</td>
                <td className="py-1 text-[var(--text-dim)]">
                  {(v?.evidence ?? []).map((ev) => {
                    const href = safeHref(ev.url);
                    const label = `${ev.filer} ${ev.form} ${ev.date}`;
                    return <span key={ev.url} className="mr-2 whitespace-nowrap">{href ? <a href={href} target="_blank" rel="noopener noreferrer" className="hover:underline">{label}</a> : label}</span>;
                  })}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function TradeView({ sankey, shipments, companySankey, materialLanes, usTrade = [], edges = [] }: { sankey: SankeyData; shipments: TradeShipment[]; companySankey: SankeyData; materialLanes: TradeShipment[]; usTrade?: UsTradeCountry[]; edges?: SupplierEdge[] }) {
  const industry = useIndustry();
  const stats = tradeStats(sankey, shipments);
  const [flowTab, setFlowTab] = useState<"country" | "company">("country");
  const hasCompany = companySankey.links.length > 0;

  return (
    <div className="space-y-3">
      <PageHeader title="Trade & Shipments" subtitle={`${INDUSTRY_LABEL[industry]} · sourcing flows, freight lanes and tariff exposure`} />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatTile label="Materials Tracked" value={stats.materialCount} icon="Boxes" accent="#34d399" />
        <StatTile label="Active Lanes" value={stats.lanes} icon="Ship" accent="#38bdf8" />
        <StatTile label="High-Risk Lanes" value={stats.highRisk} icon="TriangleAlert" accent="#ef4444" />
        <StatTile label="Top Dependency" value={`${Math.round(stats.topDep.share * 100)}%`} sub={`${stats.topDep.country} · ${stats.topDep.material}`} icon="Crosshair" accent="#f59e0b" />
      </div>

      <Panel title={flowTab === "country" ? "Sourcing Flow (Producer country → Material)" : "Sourcing Flow (Supplier → Input → Buyer)"}>
        <div className="mb-4 inline-flex rounded-lg border border-[var(--panel-border)] p-1 text-[15px] font-semibold">
          <button
            onClick={() => setFlowTab("country")}
            className={`rounded-md px-6 py-3 transition-colors ${flowTab === "country" ? "bg-[var(--accent)]/15 text-[var(--accent)]" : "text-[var(--text-dim)] hover:text-[var(--text)]"}`}
          >
            By country
          </button>
          <button
            onClick={() => hasCompany && setFlowTab("company")}
            disabled={!hasCompany}
            title={hasCompany ? "" : "No company-level supply data for this industry"}
            className={`rounded-md px-6 py-3 transition-colors ${flowTab === "company" ? "bg-[var(--accent)]/15 text-[var(--accent)]" : hasCompany ? "text-[var(--text-dim)] hover:text-[var(--text)]" : "cursor-not-allowed text-[var(--text-faint)]"}`}
          >
            By company
          </button>
        </div>
        {flowTab === "country"
          ? <RawMaterialsSankey data={sankey} variant="country" />
          : <RawMaterialsSankey data={companySankey} variant="company" />}
        {flowTab === "company" && <EdgeEvidenceList edges={edges} />}
        {flowTab === "country" && (
          <p className="mt-2 text-[10px] text-[var(--text-faint)]">
            {sankey.unit?.startsWith("$")
              ? "Band thickness = 2024 import value from each producer (UN Comtrade, importer-declared origins). Producer shares (the \"top\" labels when no trade data exists) are curated unless the material's source on the Raw Materials page says UN Comtrade. Some trade codes are broader than the material; see Raw Materials."
              : "Band thickness = producer share of supply; curated unless the material's source on the Raw Materials page says UN Comtrade."}
          </p>
        )}
      </Panel>

      <Panel title="Freight Lanes & Tariff Exposure" bodyClassName="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-[11px] text-[var(--text-dim)]">
              <th className="pb-2 pr-4 font-medium">Lane</th>
              <th className="pb-2 pr-4 font-medium">Mode</th>
              <th className="pb-2 pr-4 font-medium">Commodity</th>
              <th className="pb-2 pr-6 text-right font-medium">Volume</th>
              <th className="pb-2 pr-4 font-medium">Tariff</th>
              <th className="pb-2 text-right font-medium">Risk</th>
            </tr>
          </thead>
          <tbody>
            {shipments.map((s, i) => (
              <tr key={i} className="border-t border-[var(--panel-border)]">
                <td className="py-2 pr-4 font-medium">{s.lane}</td>
                <td className="py-2 pr-4">
                  <span className="inline-flex items-center gap-1.5 capitalize text-[var(--text-dim)]">
                    <Icon name={MODE_ICON[s.mode]} size={14} /> {s.mode}
                  </span>
                </td>
                <td className="py-2 pr-4 text-[var(--text-dim)]">{s.commodity}</td>
                <td className="py-2 pr-6 text-right tabular-nums whitespace-nowrap">{s.volume}</td>
                <td className="py-2 pr-4">
                  <span className={s.tariff.toLowerCase().includes("control") ? "text-[var(--risk-high)]" : "text-[var(--text-dim)]"}>{s.tariff}</span>
                </td>
                <td className="py-2 text-right"><RiskBadge level={s.risk} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>

      {materialLanes.length > 0 && (
        <Panel title="Raw Material Shipping Routes" bodyClassName="overflow-x-auto">
          <div className="mb-2 text-[11px] text-[var(--text-dim)]">
            How each raw material moves from its top producing countries to the country with the most tracked facilities, and the maritime chokepoints that route transits — the same lanes projected onto the map in Risk → Geopolitical. Producer shares come from UN Comtrade where mapped, otherwise curated; no per-route trade value is published.
          </div>
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[11px] text-[var(--text-dim)]">
                <th className="pb-2 pr-4 font-medium">Material</th>
                <th className="pb-2 pr-4 font-medium">Route</th>
                <th className="pb-2 pr-4 font-medium">Mode</th>
                <th className="pb-2 pr-6 text-right font-medium">Producer share</th>
                <th className="pb-2 pr-4 font-medium">Chokepoints</th>
                <th className="pb-2 text-right font-medium">Risk</th>
              </tr>
            </thead>
            <tbody>
              {[...materialLanes].sort((a, b) => a.commodity.localeCompare(b.commodity)).map((s, i) => {
                const cps = s.mode === "sea" ? chokepointsForLane(s.origin, s.destination) : [];
                return (
                  <tr key={i} className="border-t border-[var(--panel-border)] align-top">
                    <td className="py-2 pr-4 font-medium">{s.commodity}</td>
                    <td className="py-2 pr-4 text-[var(--text-dim)]">{s.origin} → {s.destination}</td>
                    <td className="py-2 pr-4">
                      <span className="inline-flex items-center gap-1.5 capitalize text-[var(--text-dim)]">
                        <Icon name={MODE_ICON[s.mode]} size={14} /> {s.mode}
                      </span>
                    </td>
                    <td className="py-2 pr-6 text-right tabular-nums whitespace-nowrap">{s.volume}</td>
                    <td className="py-2 pr-4">
                      {cps.length ? (
                        <div className="flex flex-wrap gap-1">
                          {cps.map((c) => (
                            <span key={c} className="rounded-full border border-[var(--panel-border)] bg-[var(--panel-2)] px-2 py-0.5 text-[10px] text-[var(--text-dim)]">{c}</span>
                          ))}
                        </div>
                      ) : <span className="text-[10px] text-[var(--text-faint)]">{s.mode === "air" ? "air freight" : "—"}</span>}
                    </td>
                    <td className="py-2 text-right"><RiskBadge level={s.risk} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Panel>
      )}
      <UsTradePanel rows={usTrade} />
    </div>
  );
}
