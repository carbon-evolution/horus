"use client";
import { useMemo, useState } from "react";
import { Crosshair } from "lucide-react";
import {
  ScatterChart, Scatter, XAxis, YAxis, ZAxis, Tooltip, ResponsiveContainer, LabelList,
  ReferenceLine, ReferenceArea, Cell,
} from "recharts";
import { useIndustry } from "@/lib/industry-context";
import { INDUSTRY_LABEL, type FilingRelationship, type SupplierEdge, type SupplierProfile, type RiskLevel } from "@/lib/types";
import { safeHref } from "@/lib/safe-href";
import { docShort } from "@/lib/supply-network";
import { PartnerChips } from "@/components/companies/SupplierNetwork";
import { useFocus } from "@/lib/focus";
import { PageHeader } from "@/components/ui/PageHeader";
import { rowAction } from "@/lib/row-action";
import { SortTh } from "@/components/ui/SortTh";
import { Panel } from "@/components/ui/Panel";
import { StatTile } from "@/components/ui/StatTile";
import { RiskBadge } from "@/components/ui/RiskBadge";
import { CompanyLink } from "@/components/ui/CompanyLink";

const riskColor = (v: number) => (v >= 66 ? "#ef4444" : v >= 40 ? "#f59e0b" : "#34d399");
const BAND_COLOR: Record<RiskLevel, string> = { high: "#ef4444", medium: "#f59e0b", low: "#34d399" };
const RISK_KEYS = ["financial", "cyber", "esg", "political", "disaster"] as const;

type SortKey = "name" | "buyers" | "risk" | "tier";

function Bar({ label, value }: { label: string; value: number | null }) {
  if (value === null)
    return (
      <div className="flex items-center justify-between text-[11px]">
        <span className="capitalize text-[var(--text-dim)]">{label}</span>
        <span className="text-[var(--text-faint)]" title="No sourced value for this supplier">no data</span>
      </div>
    );
  return (
    <div>
      <div className="flex items-center justify-between text-[11px]">
        <span className="capitalize text-[var(--text-dim)]">{label}</span>
        <span className="font-semibold" style={{ color: riskColor(value) }}>{value}</span>
      </div>
      <div className="mt-0.5 h-1.5 overflow-hidden rounded-full bg-[var(--panel-2)]">
        <div className="h-full rounded-full" style={{ width: `${value}%`, background: riskColor(value) }} />
      </div>
    </div>
  );
}

export function SuppliersView({ edges, profiles, filings = [] }: { edges: SupplierEdge[]; profiles: SupplierProfile[]; filings?: FilingRelationship[] }) {
  const industry = useIndustry();
  const { active, matchesText, toggleFocus, nameToId } = useFocus();

  const [selName, setSelName] = useState<string | null>(profiles[0]?.name ?? null);
  const [sortKey, setSortKey] = useState<SortKey>("risk");
  const [sortDir, setSortDir] = useState<1 | -1>(-1);

  const sorted = useMemo(() => {
    const val = (p: SupplierProfile): number | string =>
      sortKey === "name" ? p.name
      : sortKey === "buyers" ? p.buyers.length
      : sortKey === "tier" ? p.tier
      : p.overallRisk ?? -1;
    return [...profiles].sort((a, b) => {
      const av = val(a), bv = val(b);
      if (typeof av === "string") return sortDir * av.localeCompare(bv as string);
      return sortDir * ((av as number) - (bv as number));
    });
  }, [profiles, sortKey, sortDir]);

  const selected = profiles.find((p) => p.name === selName) ?? profiles[0];
  const toggleSort = (k: SortKey) => {
    if (k === sortKey) setSortDir((d) => (d === 1 ? -1 : 1));
    else { setSortKey(k); setSortDir(k === "name" ? 1 : -1); }
  };

  // headline stats
  const highRisk = profiles.filter((p) => p.overallBand === "high").length;
  const soleSource = profiles.filter((p) => p.dependency.soleSource).length;
  const mostUsed = profiles.reduce((a, b) => (b.buyers.length > a.buyers.length ? b : a), profiles[0]);
  const scored = profiles.filter((p) => p.overallRisk !== null && p.overallBand !== null);

  const maxBuyers = Math.max(2, ...profiles.map((p) => p.buyers.length));
  const buyersThresh = maxBuyers / 2;
  const scatter = scored.map((p) => ({
    name: p.name, x: p.buyers.length, y: p.overallRisk as number, inputs: p.riskInputs ?? 0,
    z: p.dependency.soleSource ? 2 : 1, color: BAND_COLOR[p.overallBand as RiskLevel], band: p.overallBand, sole: p.dependency.soleSource,
    lbl: 0,
  }));
  // Stagger labels of dots that sit on top of each other (same buyers, risk
  // within a few points), so every name stays readable.
  [...scatter].sort((a, b) => a.x - b.x || b.y - a.y).forEach((p, i, arr) => {
    const prev = arr[i - 1];
    if (prev && prev.x === p.x && prev.y - p.y < 6) p.lbl = prev.lbl + 1;
  });

  // A plain function, not a component: rendering <Arrow /> from a value
  // created during render remounts it every pass (react-hooks/static-components).
  // buyer → supplier network (multi-tier edges) — kept as a secondary view
  // Buyers: curated edges plus every company whose SEC filings name suppliers (#76).
  const buyers = useMemo(
    () => [...new Set([...edges.map((e) => e.buyer), ...filings.map((f) => f.company)])],
    [edges, filings],
  );
  const [picked, setPicked] = useState<string>(buyers[0] ?? "");
  const focusedBuyer = active ? buyers.find((b) => matchesText(b)) : undefined;
  const buyer = focusedBuyer ?? picked;
  const rows = edges.filter((e) => e.buyer === buyer);
  const curatedNames = new Set(rows.map((e) => e.supplier.toLowerCase()));
  const filingSuppliers = filings.filter((f) => f.company === buyer && f.side === "upstream" && !curatedNames.has(f.counterpart.toLowerCase()));
  const filingCustomers = filings.filter((f) => f.company === buyer && f.side === "downstream");
  const filingPartners = filings.filter((f) => f.company === buyer && f.side === "partner");
  const supplierCount = (b: string) =>
    new Set([...edges.filter((e) => e.buyer === b).map((e) => e.supplier.toLowerCase()),
      ...filings.filter((f) => f.company === b && f.side === "upstream").map((f) => f.counterpart.toLowerCase())]).size;

  return (
    <div className="space-y-3">
      <PageHeader title="Suppliers & Vendors" subtitle={`${INDUSTRY_LABEL[industry]} · supplier intelligence + multi-tier dependencies`} />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatTile label="Suppliers Tracked" value={profiles.length} icon="Users" accent="#a78bfa" />
        <StatTile label="High-Risk Suppliers" value={highRisk} icon="TriangleAlert" accent="#ef4444" />
        <StatTile label="No Tracked Alternate" value={soleSource} icon="Ban" accent="#f59e0b" sub="in the curated link list" />
        <StatTile label="Most Depended-On" value={mostUsed?.buyers.length ?? 0} sub={mostUsed ? `${mostUsed.name} · buyers` : undefined} icon="Crosshair" accent="#38bdf8" />
      </div>

      {/* ── Supplier-risk matrix: dependent buyers × overall risk (#94) ── */}
      <Panel title="Supplier-Risk Matrix" action={`${scored.length} of ${profiles.length} suppliers scored`}>
        <div className="text-[11px] text-[var(--text-dim)]">
          Each dot is a supplier · x = tracked buyers that depend on it · y = overall risk (mean of the sub-scores that have data) · colour = risk band · larger = no alternate supplier in the curated link list (not proof of sole sourcing). Top-right = critical exposure. Spend is not shown: no public source.
        </div>
        <div className="mt-2 h-[300px] w-full">
          <ResponsiveContainer width="100%" height="100%">
            <ScatterChart margin={{ top: 12, right: 40, bottom: 28, left: 8 }}>
              <ReferenceArea x1={buyersThresh} x2={maxBuyers} y1={66} y2={100} fill="#ef4444" fillOpacity={0.06} />
              <ReferenceLine x={buyersThresh} stroke="#334155" strokeDasharray="3 3" />
              <ReferenceLine y={66} stroke="#334155" strokeDasharray="3 3" />
              <XAxis type="number" dataKey="x" name="Buyers" domain={[0, maxBuyers + 0.6]} ticks={Array.from({ length: maxBuyers + 1 }, (_, i) => i)} allowDecimals={false}
                tick={{ fontSize: 11, fill: "#8b98b8" }} label={{ value: "Dependent buyers →", position: "bottom", fontSize: 11, fill: "#64748b" }} />
              <YAxis type="number" dataKey="y" name="Risk" domain={[0, 100]}
                tick={{ fontSize: 11, fill: "#8b98b8" }} label={{ value: "Overall risk ↑", angle: -90, position: "insideLeft", fontSize: 11, fill: "#64748b" }} />
              <ZAxis type="number" dataKey="z" range={[90, 340]} />
              <Tooltip
                cursor={{ strokeDasharray: "3 3" }}
                // eslint-disable-next-line @typescript-eslint/no-explicit-any
                content={({ payload }: any) => {
                  const p = payload?.[0]?.payload;
                  if (!p) return null;
                  return (
                    <div className="rounded-lg border border-[var(--panel-border)] bg-[var(--bg)]/95 px-2.5 py-1.5 text-xs">
                      <div className="font-semibold">{p.name}</div>
                      <div className="text-[11px] text-[var(--text-dim)]">{p.x} buyer{p.x === 1 ? "" : "s"} · risk {p.y} ({p.inputs} of 5 inputs)</div>
                      <div className="text-[11px] capitalize" style={{ color: p.color }}>{p.band} risk{p.sole ? " · no tracked alternate" : ""}</div>
                    </div>
                  );
                }}
              />
              {/* eslint-disable-next-line @typescript-eslint/no-explicit-any */}
              <Scatter data={scatter} onClick={(d: any) => d?.name && setSelName(d.name)}>
                {scatter.map((s) => (
                  <Cell key={s.name} fill={s.color} fillOpacity={selected?.name === s.name ? 1 : 0.7}
                    stroke={selected?.name === s.name ? "#e2e8f0" : "none"} strokeWidth={2} style={{ cursor: "pointer" }} />
                ))}
                <LabelList
                  dataKey="name"
                  // eslint-disable-next-line @typescript-eslint/no-explicit-any
                  content={(props: any) => {
                    const lbl = scatter[props.index]?.lbl ?? 0;
                    const x = Number(props.x) + Number(props.width) + 4, y = Number(props.y) + Number(props.height) / 2 + 3 + lbl * 11;
                    return <text x={x} y={y} fontSize={10} fill="#8b98b8">{props.value}</text>;
                  }}
                />
              </Scatter>
            </ScatterChart>
          </ResponsiveContainer>
        </div>
      </Panel>

      {/* ── Comparison table + supplier profile ── */}
      <div className="grid grid-cols-1 gap-3 xl:grid-cols-5">
        <Panel title="Compare Suppliers" bodyClassName="overflow-x-auto" className="xl:col-span-3">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[11px] text-[var(--text-dim)]">
                <SortTh active={sortKey === "name"} ascending={sortDir === 1} onSort={() => toggleSort("name")}>Supplier</SortTh>
                <SortTh active={sortKey === "tier"} ascending={sortDir === 1} onSort={() => toggleSort("tier")}>Tier</SortTh>
                <SortTh active={sortKey === "buyers"} ascending={sortDir === 1} onSort={() => toggleSort("buyers")} right>Buyers</SortTh>
                <SortTh active={sortKey === "risk"} ascending={sortDir === 1} onSort={() => toggleSort("risk")}>Overall risk</SortTh>
                <th className="pb-2 text-right font-medium" title="Sub-scores with a sourced value (financial, cyber, ESG, political, disaster)">Inputs</th>
              </tr>
            </thead>
            <tbody>
              {sorted.map((p) => {
                const sel = p.name === selected?.name;
                return (
                  <tr key={p.name} onClick={() => setSelName(p.name)}
                    className={`cursor-pointer border-t border-[var(--panel-border)] transition-colors ${sel ? "bg-[var(--accent)]/10" : "hover:bg-[var(--panel-2)]"}`}>
                    <td className="py-2 pr-3">
                      <div className="flex items-center gap-1.5 font-medium">
                        <button type="button" aria-pressed={sel} className="cursor-pointer text-left font-medium">{p.name}</button>
                        {p.dependency.soleSource && <span className="rounded bg-[#f8717122] px-1 text-[9px] font-semibold text-[#f87171]" title="No other supplier of this input in the curated link list">NO ALT.</span>}
                      </div>
                      <div className="text-[10px] text-[var(--text-faint)]">{p.country ?? "country n/a"} · {p.products.slice(0, 2).join(", ")}</div>
                    </td>
                    <td className="py-2 pr-3"><span className="rounded bg-[var(--panel-2)] px-1.5 py-0.5 text-[11px] text-[var(--text-dim)]">T{p.tier}</span></td>
                    <td className="py-2 pr-3 text-right tabular-nums">{p.buyers.length}</td>
                    <td className="py-2 pr-3">
                      {p.overallRisk === null ? <span className="text-[11px] text-[var(--text-faint)]">no data</span> : (
                        <div className="flex items-center gap-2">
                          <div className="h-1.5 w-16 overflow-hidden rounded-full bg-[var(--panel-2)]">
                            <div className="h-full rounded-full" style={{ width: `${p.overallRisk}%`, background: riskColor(p.overallRisk) }} />
                          </div>
                          <span className="tabular-nums text-[11px]" style={{ color: riskColor(p.overallRisk) }}>{p.overallRisk}</span>
                        </div>
                      )}
                    </td>
                    <td className="py-2 text-right tabular-nums text-[11px] text-[var(--text-dim)]">{p.riskInputs ?? 0}/5</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </Panel>

        {/* selected supplier profile */}
        {selected && (
          <Panel title="Supplier Profile" className="xl:col-span-2">
            <div className="space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <div className="text-lg font-bold">{selected.companyId ? <CompanyLink name={selected.name} /> : selected.name}</div>
                  <div className="text-xs text-[var(--text-dim)]">{selected.country ?? "country n/a"} · Tier {selected.tier}{selected.tracked ? " · tracked company" : ""}</div>
                </div>
                {selected.overallBand && selected.overallRisk !== null
                  ? <RiskBadge level={selected.overallBand} label={`Overall Risk: ${selected.overallRisk}`} />
                  : <span className="text-xs text-[var(--text-faint)]">Overall risk: no data</span>}
              </div>

              <div>
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-[var(--text-faint)]">Risk Breakdown</div>
                <div className="space-y-1.5">
                  {RISK_KEYS.map((k) => <Bar key={k} label={k} value={selected.risk[k]} />)}
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div>
                  <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-[var(--text-faint)]">Dependency</div>
                  <div className="flex flex-wrap gap-1.5 text-[11px]">
                    <span className={`rounded px-1.5 py-0.5 ${selected.dependency.soleSource ? "bg-[#f8717133] text-[#f87171]" : "bg-[var(--panel-2)] text-[var(--text-dim)]"}`}>
                      {selected.dependency.soleSource ? "No tracked alternate" : "Alternates tracked"}
                    </span>
                    <span className="rounded bg-[var(--panel-2)] px-1.5 py-0.5 text-[var(--text-dim)]">{selected.dependency.alternates} alternate(s)</span>
                  </div>
                </div>
              </div>

              <div>
                <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-[var(--text-faint)]">Supplies</div>
                <div className="text-[11px] text-[var(--text-dim)]">{selected.products.join(", ")}</div>
                <div className="mt-1 text-[11px] text-[var(--text-faint)]">To: {selected.buyers.map((b, i) => <span key={b}>{i > 0 && ", "}<CompanyLink name={b} /></span>)}</div>
              </div>
              <p className="text-[10px] text-[var(--text-faint)]">
                Financial, cyber and ESG come from the supplier&apos;s own computed scores when it is a tracked company; political = World Bank WGI political instability; disaster = INFORM natural-hazard index (EC JRC). Links are curated. Delivery, quality and spend are not shown: no public source.
              </p>
            </div>
          </Panel>
        )}
      </div>

      {/* ── Buyer → supplier network (multi-tier edges) ── */}
      <div className="grid grid-cols-1 gap-3 xl:grid-cols-4">
        <Panel title="Buyers" className="xl:col-span-1" bodyClassName="p-2">
          <ul className="space-y-0.5">
            {buyers.map((b) => {
              const id = nameToId(b);
              return (
                <li key={b} className="flex items-center gap-1">
                  <button
                    onClick={() => setPicked(b)}
                    className={`flex-1 rounded-md px-3 py-2 text-left text-sm transition-colors ${
                      buyer === b ? "bg-[var(--accent)]/15 text-[var(--accent)]" : "text-[var(--text-dim)] hover:bg-white/5"
                    }`}
                  >
                    {b}
                    <span className="ml-1 text-[10px] text-[var(--text-faint)]">{supplierCount(b)} suppliers</span>
                  </button>
                  {id && (
                    <button
                      onClick={() => toggleFocus(id)}
                      title={matchesText(b) ? "Clear focus" : "Focus across all pages"}
                      className={`shrink-0 px-1.5 ${matchesText(b) ? "text-[var(--accent)]" : "text-[var(--text-faint)] hover:text-[var(--text-dim)]"}`}
                    >
                      <Crosshair size={13} />
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        </Panel>

        <Panel title={`${buyer} — Supplier Network`} className="xl:col-span-3" bodyClassName="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="text-left text-[11px] text-[var(--text-dim)]">
                <th className="pb-2 pr-3 font-medium">Supplier</th>
                <th className="pb-2 pr-3 font-medium">Tier</th>
                <th className="pb-2 pr-3 font-medium">Material / Input</th>
                <th className="pb-2 pr-3 text-right font-medium">Annual Spend</th>
                <th className="pb-2 text-right font-medium">Risk</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((e, i) => (
                <tr key={i} {...rowAction(() => setSelName(e.supplier))}
                  className={`cursor-pointer border-t border-[var(--panel-border)] transition-colors hover:bg-[var(--panel-2)]`}>
                  <td className="py-2 pr-3 font-medium"><CompanyLink name={e.supplier} /></td>
                  <td className="py-2 pr-3"><span className="rounded bg-[var(--panel-2)] px-1.5 py-0.5 text-[11px] text-[var(--text-dim)]">Tier {e.tier}</span></td>
                  <td className="py-2 pr-3 text-[var(--text-dim)]">{e.material}</td>
                  <td className="py-2 text-right">{e.risk ? <RiskBadge level={e.risk} /> : <span className="text-[11px] text-[var(--text-faint)]">no data</span>}</td>
                </tr>
              ))}
              {filingSuppliers.map((f) => (
                <tr key={`f-${f.counterpart}`} className="border-t border-[var(--panel-border)]">
                  <td className="py-2 pr-3 font-medium"><CompanyLink name={f.counterpart} /></td>
                  <td className="py-2 pr-3"><span className="rounded bg-[var(--panel-2)] px-1.5 py-0.5 text-[11px] text-[var(--text-faint)]">SEC</span></td>
                  <td className="py-2 pr-3 text-[var(--text-dim)]"><FilingCite f={f} /></td>
                  <td className="py-2 pr-3 text-right text-[var(--text-faint)]">—</td>
                  <td className="py-2 text-right text-[11px] text-[var(--text-faint)]">not assessed</td>
                </tr>
              ))}
            </tbody>
          </table>
          {filingCustomers.length > 0 && (
            <div className="mt-4 border-t border-[var(--panel-border)] pt-3">
              <div className="mb-2 text-[11px] font-medium text-[var(--text-dim)]">{buyer} — Customers ({filingCustomers.length}, from SEC filings)</div>
              <div className="flex flex-wrap gap-1.5">
                {filingCustomers.map((f) => (
                  <span key={f.counterpart} className="rounded-md border border-[var(--panel-border)] bg-[var(--panel-2)] px-2 py-1 text-xs">
                    <CompanyLink name={f.counterpart} /> <span className="text-[10px] text-[var(--text-faint)]"><FilingCite f={f} /></span>
                  </span>
                ))}
              </div>
            </div>
          )}
          {filingPartners.length > 0 && <PartnerChips partners={filingPartners} />}
          {(filingSuppliers.length > 0 || filingCustomers.length > 0 || filingPartners.length > 0) && (
            <p className="mt-2 text-[10px] text-[var(--text-faint)]">SEC rows: stated in an SEC filing (SEC EDGAR via GDELT Cloud); spend and risk are not assessed.</p>
          )}
        </Panel>
      </div>
    </div>
  );
}

function FilingCite({ f }: { f: FilingRelationship }) {
  const who = f.statedBy === "company" ? f.company : f.counterpart;
  const label = `${who}'s ${docShort(f.document)}`;
  const href = safeHref(f.url);
  return href ? (
    <a href={href} target="_blank" rel="noopener noreferrer" title={`${who}'s ${f.document}`} className="underline decoration-dotted hover:text-[var(--text)]">{label}</a>
  ) : (
    <span title={f.document}>{label}</span>
  );
}
