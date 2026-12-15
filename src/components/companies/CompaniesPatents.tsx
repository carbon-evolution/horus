"use client";
import { safeHref } from "@/lib/safe-href";
import { BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, ComposedChart, Line, Legend } from "recharts";
import { useIndustry } from "@/lib/industry-context";
import { INDUSTRY_LABEL, type PatentRow, type ResearchRow, type Company, type Facility } from "@/lib/types";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { StatTile } from "@/components/ui/StatTile";
import { AiInsight } from "@/components/ui/AiInsight";
import { CompanyLink } from "@/components/ui/CompanyLink";
import { WORLD_LAND_PATH } from "@/lib/world-land-path";

const num = (s: string) => parseFloat(s.replace(/[^0-9.]/g, "")) || 0;

const W = 720, H = 360;
const px = (lng: number) => ((lng + 180) / 360) * W;
const py = (lat: number) => ((90 - lat) / 180) * H;

// World map with a patent-count bubble at each company HQ (geo derived from
// the tracked HQ facility — patents data itself carries no location).
function InnovationMap({ spots }: { spots: { name: string; total: number; lat: number; lng: number; city: string; country: string }[] }) {
  const max = Math.max(...spots.map((s) => s.total), 1);
  return (
    <div className="relative mx-auto aspect-[2/1] w-full overflow-hidden rounded-lg border border-[var(--panel-border)] bg-[var(--panel-2)]">
      <svg viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="xMidYMid meet" className="absolute inset-0 h-full w-full">
        <path d={WORLD_LAND_PATH} fill="#1b2740" fillOpacity={0.85} stroke="#2b3b5a" strokeWidth={0.4} />
        {spots.map((s) => {
          const r = 4 + Math.sqrt(s.total / max) * 14;
          const x = px(s.lng), y = py(s.lat);
          return (
            <g key={s.name}>
              <circle cx={x} cy={y} r={r} fill="var(--accent)" fillOpacity={0.16} stroke="var(--accent)" strokeOpacity={0.6} strokeWidth={0.8}>
                <title>{`${s.name} · ${s.city}, ${s.country} — ${s.total.toLocaleString()} patents`}</title>
              </circle>
              <circle cx={x} cy={y} r={1.8} fill="var(--accent)" />
              {r > 9 && (
                <text x={x} y={y - r - 3} textAnchor="middle" fontSize={9} fill="#8695ab">{s.name}</text>
              )}
            </g>
          );
        })}
      </svg>
    </div>
  );
}

export function CompaniesPatents({
  patents: allPatents,
  research,
  companies,
  facilities,
}: {
  patents: PatentRow[];
  research: ResearchRow[];
  companies: Company[];
  facilities: Facility[];
}) {
  const industry = useIndustry();
  const patents = [...allPatents].sort((a, b) => b.total - a.total);
  const chart = patents.map((p) => ({ company: p.company, total: p.total }));

  const totalPatents = patents.reduce((s, p) => s + p.total, 0);
  const stated = patents.some((p) => p.scope);     // company statements: bases differ, so no grand total
  const scopes = new Set(patents.map((p) => p.scope ?? "USPTO"));
  const pendingKnown = patents.filter((p) => p.pending != null);
  const totalPending = pendingKnown.reduce((s, p) => s + (p.pending ?? 0), 0);
  const leader = patents[0];
  const domainTotals = patents.flatMap((p) => p.categories).reduce<Record<string, number>>((a, c) => ((a[c.name] = (a[c.name] ?? 0) + c.count), a), {});
  const topDomain = Object.entries(domainTotals).sort((a, b) => b[1] - a[1])[0];

  // R&D spend for EVERY tracked company with a reported R&D line (#112), with
  // its stated patent count where it states one. Before, only companies with a
  // patent count were plotted, so the intensity "leader" ignored most of them.
  const rndVal = (r: ResearchRow) => r.rndUsdB ?? (r.rndExpense === "—" ? null : num(r.rndExpense));
  const pctVal = (r: ResearchRow) => r.rndPct ?? (r.rndPctRevenue === "—" ? null : num(r.rndPctRevenue));
  const rndRows = research
    .filter((r) => rndVal(r) != null)
    .map((r) => {
      const p = patents.find((x) => x.company.toLowerCase() === r.company.toLowerCase());
      return { company: r.company, rnd: rndVal(r) as number, rndPct: pctVal(r), patents: p ? p.total : null };
    })
    .sort((a, b) => b.rnd - a.rnd);
  const intensityLeader = [...rndRows].filter((r) => r.rndPct != null).sort((a, b) => (b.rndPct as number) - (a.rndPct as number))[0];
  const hasDomains = patents.some((p) => p.categories && p.categories.length > 0);
  const notStated = research.filter((r) => !patents.some((p) => p.company.toLowerCase() === r.company.toLowerCase()));

  // HQ location per company → innovation map bubbles.
  const nameToId = new Map(companies.map((c) => [c.name.toLowerCase(), c.id]));
  const mapSpots = patents.flatMap((p) => {
    const id = nameToId.get(p.company.toLowerCase());
    const hq = facilities.find((f) => f.companyId === id && f.type === "hq") ?? facilities.find((f) => f.companyId === id);
    return hq ? [{ name: p.company, total: p.total, lat: hq.lat, lng: hq.lng, city: hq.city, country: hq.country }] : [];
  });

  const summary = !patents.length
    ? `No patent data yet for ${INDUSTRY_LABEL[industry]}. None of its tracked companies states a patent count in an SEC annual report; USPTO counts will follow once the API key is added. R&D spend below is from company filings.`
    : stated
    ? `${patents.length} tracked ${INDUSTRY_LABEL[industry]} companies state their patent holdings in their latest SEC annual report. ` +
      (scopes.size > 1 ? "They count on different bases (worldwide, US only, patent families...), so the figures are shown side by side and not added up. " : "") +
      (leader ? `${leader.company} states the largest portfolio (${leader.total.toLocaleString()}, ${leader.scope ?? "USPTO"}). ` : "") +
      (intensityLeader ? `Across all ${rndRows.length} companies reporting R&D, ${intensityLeader.company} has the highest R&D intensity at ${(intensityLeader.rndPct as number).toFixed(1)}% of revenue.` : "")
    : `${totalPatents.toLocaleString()} granted patents across ${patents.length} tracked ${INDUSTRY_LABEL[industry]} companies (USPTO)` +
    (pendingKnown.length ? `, with ${totalPending.toLocaleString()} pending. ` : ". ") +
    (leader ? `${leader.company} leads the portfolio (${leader.total.toLocaleString()} patents). ` : "") +
    (intensityLeader ? `${intensityLeader.company} has the highest R&D intensity at ${(intensityLeader.rndPct as number).toFixed(1)}% of revenue. ` : "") +
    (topDomain ? `Innovation is concentrated in ${topDomain[0]}, the most-patented technology domain — a signal of where the next competitive edge is being built.` : "");

  return (
    <div className="space-y-3">
      <PageHeader title="Research & Patents" subtitle={`${INDUSTRY_LABEL[industry]} · intellectual-property output and technology domains`} />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {stated ? (
          <StatTile label="Companies Reporting" value={patents.length} icon="FileText" accent="#38bdf8" sub="stated in 10-K / 20-F" />
        ) : (
          <StatTile label="Granted Patents" value={patents.length ? totalPatents.toLocaleString() : "—"} icon="FileText" accent="#38bdf8" sub={patents.length ? "USPTO" : "USPTO key pending"} />
        )}
        <StatTile label="Stating Pending" value={pendingKnown.length ? (stated ? pendingKnown.length : totalPending.toLocaleString()) : "—"} icon="Clock" accent="#f59e0b" sub={stated && pendingKnown.length ? "companies" : undefined} />
        <StatTile label="Top Innovator" value={leader?.total.toLocaleString() ?? "—"} sub={leader?.company} icon="Award" accent="#a78bfa" />
        {hasDomains
          ? <StatTile label="Lead Domain" value={topDomain?.[0] ?? "—"} icon="Cpu" accent="#34d399" />
          : <StatTile label="Top R&D Intensity" value={intensityLeader ? `${(intensityLeader.rndPct as number).toFixed(1)}%` : "—"} sub={intensityLeader?.company} icon="Cpu" accent="#34d399" />}
      </div>

      <AiInsight text={summary} />

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
        {mapSpots.length > 0 && (
          <Panel title="Innovation Map — Patent Output by HQ">
            <InnovationMap spots={mapSpots} />
            <p className="mt-2 text-[10px] text-[var(--text-faint)]">Bubble size = active patents; location = company headquarters.</p>
          </Panel>
        )}
        {rndRows.length > 0 && (
          <Panel title="R&D Investment vs Stated Patents" action="TTM, company filings">
            <ResponsiveContainer width="100%" height={280}>
              <ComposedChart data={rndRows} margin={{ top: 6, right: 0, bottom: 4, left: -8 }}>
                <XAxis dataKey="company" tick={{ fill: "#8695ab", fontSize: 10 }} interval={0} angle={-25} textAnchor="end" height={54} />
                <YAxis yAxisId="rnd" tick={{ fill: "#5b6a80", fontSize: 10 }} />
                <YAxis yAxisId="pat" orientation="right" tick={{ fill: "#5b6a80", fontSize: 10 }} />
                <Tooltip cursor={{ fill: "#ffffff", fillOpacity: 0.04 }} contentStyle={{ background: "#0d1420", border: "1px solid #1e2a3d", borderRadius: 8, fontSize: 12 }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Bar yAxisId="rnd" dataKey="rnd" name="R&D Spend ($B)" fill="#f59e0b" radius={[3, 3, 0, 0]} />
                <Line yAxisId="pat" type="monotone" dataKey="patents" name="Stated patents" stroke="#38bdf8" strokeWidth={0} connectNulls={false} dot={{ r: 4 }} />
              </ComposedChart>
            </ResponsiveContainer>
          </Panel>
        )}

        {chart.length > 0 && (
        <Panel title="Stated Patent Holdings" action="bases differ; not comparable one-to-one">
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={chart} margin={{ top: 6, right: 8, bottom: 4, left: -8 }}>
              <XAxis dataKey="company" tick={{ fill: "#8695ab", fontSize: 10 }} interval={0} angle={-25} textAnchor="end" height={54} />
              <YAxis tick={{ fill: "#5b6a80", fontSize: 10 }} />
              <Tooltip cursor={{ fill: "#ffffff", fillOpacity: 0.04 }} contentStyle={{ background: "#0d1420", border: "1px solid #1e2a3d", borderRadius: 8, fontSize: 12 }} />
              <Bar dataKey="total" name="Patents stated" fill="#3b82f6" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </Panel>
        )}

        {hasDomains && (
        <Panel title="Technology Domain Distribution" bodyClassName="space-y-3">
          {patents.slice(0, 5).map((p) => {
            const max = Math.max(...p.categories.map((c) => c.count), 1);
            return (
              <div key={p.company}>
                <div className="mb-1 text-xs font-medium">{p.company}</div>
                <div className="flex gap-1">
                  {p.categories.map((c, i) => (
                    <div
                      key={c.name}
                      title={`${c.name}: ${c.count}`}
                      className="h-2.5 rounded-sm"
                      style={{ width: `${(c.count / max) * 40 + 8}%`, background: ["#3b82f6", "#a78bfa", "#34d399"][i % 3] }}
                    />
                  ))}
                </div>
              </div>
            );
          })}
          <div className="flex gap-3 pt-1 text-[10px] text-[var(--text-dim)]">
            <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-sm bg-[#3b82f6]" />Core Tech</span>
            <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-sm bg-[#a78bfa]" />Materials</span>
            <span className="inline-flex items-center gap-1"><span className="h-2 w-2 rounded-sm bg-[#34d399]" />Packaging</span>
          </div>
        </Panel>
        )}
      </div>

      <Panel title="Patent Portfolio" bodyClassName="overflow-x-auto" action={stated ? "company-stated counts, SEC annual reports" : undefined}>
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-[11px] text-[var(--text-dim)]">
              <th className="pb-2 font-medium">Company</th>
              <th className="pb-2 text-right font-medium">Total</th>
              <th className="pb-2 text-right font-medium">Pending</th>
              <th className="pb-2 text-right font-medium">R&D Spend</th>
              <th className="pb-2 text-right font-medium">R&D % Rev</th>
              <th className="pb-2 font-medium">{stated ? "Basis · as of" : "Top Domains"}</th>
            </tr>
          </thead>
          <tbody>
            {patents.map((p) => {
              const r = research.find((x) => x.company.toLowerCase() === p.company.toLowerCase());
              return (
                <tr key={p.company} className="border-t border-[var(--panel-border)]">
                  <td className="py-2 font-medium"><CompanyLink name={p.company} /></td>
                  <td className="py-2 text-right tabular-nums">{p.total.toLocaleString()}</td>
                  <td className="py-2 text-right tabular-nums text-[var(--text-dim)]">{p.pending != null ? p.pending.toLocaleString() : "—"}</td>
                  <td className="py-2 text-right tabular-nums text-[var(--text-dim)]">{r?.rndExpense ?? "—"}</td>
                  <td className="py-2 text-right tabular-nums text-[var(--text-dim)]">{r?.rndPctRevenue ?? "—"}</td>
                  <td className="py-2 text-[var(--text-dim)]">
                    {p.scope ? (
                      <span title={p.statement}>
                        {p.scope} · {p.asOf}{" "}
                        {p.url && safeHref(p.url) && <a href={safeHref(p.url)!} target="_blank" rel="noopener noreferrer" className="text-[var(--accent)] hover:underline">{p.form}</a>}
                      </span>
                    ) : p.categories.map((c) => c.name).join(", ") || "—"}
                  </td>
                </tr>
              );
            })}
            {notStated.map((r) => (
              <tr key={`ns-${r.company}`} className="border-t border-[var(--panel-border)] text-[var(--text-dim)]">
                <td className="py-2"><CompanyLink name={r.company} /></td>
                <td className="py-2 text-right">—</td>
                <td className="py-2 text-right">—</td>
                <td className="py-2 text-right tabular-nums">{r.rndExpense}</td>
                <td className="py-2 text-right tabular-nums">{r.rndPctRevenue}</td>
                <td className="py-2 text-[11px] text-[var(--text-faint)]">No patent count stated in an SEC annual report (or not an SEC filer); USPTO counts need the API key</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
    </div>
  );
}
