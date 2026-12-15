"use client";
import { useState } from "react";
import Link from "next/link";
import { LineChart, Line, BarChart, Bar, XAxis, YAxis, Tooltip, ResponsiveContainer, Legend } from "recharts";
import { useIndustry } from "@/lib/industry-context";
import { safeHref } from "@/lib/safe-href";
import {
  INDUSTRY_LABEL,
  type Company,
  type CompanyMeta,
  type Facility,
  type FinancialTTMPoint,
  type NewsItem,
  type PatentRow,
  type Holdings,
  type Filing,
  type FinancialHistory,
  type Scores,
  type SupplierEdge,
  type FilingRelationship,
} from "@/lib/types";
import { Panel } from "@/components/ui/Panel";
import { StatTile } from "@/components/ui/StatTile";
import { RiskBadge } from "@/components/ui/RiskBadge";
import { NewsFeed } from "@/components/dashboard/NewsFeed";
import { CompanyLink } from "@/components/ui/CompanyLink";
import { CompanyLogo } from "@/components/ui/CompanyLogo";
import { CompanyScorecard } from "./CompanyScorecard";
import { SupplierNetwork } from "./SupplierNetwork";
import { ManufacturingFootprint } from "@/components/dashboard/ManufacturingFootprint";

export function CompanyProfile({
  id,
  company,
  meta: m,
  ttm,
  facilities: allFacilities,
  news: allNews,
  patents: allPatents,
  holdings,
  filings,
  history,
  scores,
  summary,
  supplierEdges,
  filingRelationships = [],
  companyNews = [],
}: {
  id: string;
  company: Company;
  meta: CompanyMeta;
  ttm: FinancialTTMPoint[];
  facilities: Facility[];
  news: NewsItem[];
  patents: PatentRow[];
  holdings: Holdings | null;
  filings: Filing[];
  history: FinancialHistory | null;
  scores: Scores | null;
  summary: string | null;
  supplierEdges: SupplierEdge[];
  filingRelationships?: FilingRelationship[];
  companyNews?: NewsItem[];
}) {
  const industry = useIndustry();
  const [allNewsShown, setAllNewsShown] = useState(false);
  const [allFilingsShown, setAllFilingsShown] = useState(false);

  if (!company) {
    return (
      <div className="rounded-xl border border-[var(--panel-border)] bg-[var(--panel)] p-6">
        <p className="text-sm text-[var(--text-dim)]">
          <span className="font-medium text-[var(--text)]">{id}</span> is not tracked in {INDUSTRY_LABEL[industry]}. Switch
          the Industry Focus in the sidebar, or <Link href={`/${industry}/companies`} className="text-[var(--accent)] hover:underline">browse companies</Link>.
        </p>
      </div>
    );
  }

  const facilities = allFacilities.filter((f) => f.companyId === id);
  // The company's own feed (#80) first, then its industry-feed items; deduped by headline.
  const seenHeadlines = new Set<string>();
  const companyFeed = [...companyNews, ...allNews.filter((n) => n.company.toLowerCase() === company.name.toLowerCase())]
    .filter((n) => !seenHeadlines.has(n.headline.toLowerCase()) && seenHeadlines.add(n.headline.toLowerCase()))
    .sort((a, b) => (b.date ?? "").localeCompare(a.date ?? ""));
  const news = allNewsShown ? companyFeed : companyFeed.slice(0, 6);
  const shownFilings = allFilingsShown ? filings : filings.slice(0, 6);
  const patent = allPatents.find((p) => p.company.toLowerCase() === company.name.toLowerCase());

  // Merge the SEC-filing annual series (R&D / capex / acquisitions) into one
  // year-indexed dataset for the grouped bar chart.
  const spendByYear = new Map<number, { year: number; rnd?: number; capex?: number; acquisitions?: number }>();
  for (const key of ["rnd", "capex", "acquisitions"] as const) {
    for (const p of history?.[key] ?? []) {
      const row = spendByYear.get(p.year) ?? { year: p.year };
      row[key] = p.val;
      spendByYear.set(p.year, row);
    }
  }
  const spendSeries = [...spendByYear.values()].sort((a, b) => a.year - b.year);
  const latestAcq = history?.acquisitions?.at(-1);

  // Annual revenue / net income (FY) — longer horizon than the TTM trend above.
  const perfByYear = new Map<number, { year: number; revenue?: number; netIncome?: number }>();
  for (const key of ["revenue", "netIncome"] as const) {
    for (const p of history?.[key] ?? []) {
      const row = perfByYear.get(p.year) ?? { year: p.year };
      row[key] = p.val;
      perfByYear.set(p.year, row);
    }
  }
  const perfSeries = [...perfByYear.values()].sort((a, b) => a.year - b.year);
  const revRows = perfSeries.filter((r) => r.revenue != null && r.revenue > 0);
  const revFirst = revRows[0];
  const revLast = revRows.at(-1);
  const revCagr =
    revFirst && revLast && revLast.year > revFirst.year
      ? (Math.pow(revLast.revenue! / revFirst.revenue!, 1 / (revLast.year - revFirst.year)) - 1) * 100
      : null;

  return (
    <div className="space-y-3">
      {/* header */}
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <CompanyLogo id={company.id} name={company.name} size={44} />
          <div>
            <div className="flex items-center gap-2">
              <Link href={`/${industry}/companies`} className="text-xs text-[var(--accent)] hover:underline">← Companies</Link>
            </div>
            <h1 className="mt-1 text-xl font-bold">{company.name}</h1>
            {m.description && <p className="max-w-2xl text-xs text-[var(--text-dim)]">{m.description}</p>}
            {m.summary && <p className="mt-1 max-w-3xl text-xs text-[var(--text-faint)]">{m.summary}</p>}
            <MetaSource m={m} />
          </div>
        </div>
        {m.exposure && <RiskBadge level={m.exposure} label={`Supply Exposure: ${m.exposure}`} />}
      </div>

      {/* AI executive summary */}
      {summary && (
        <div className="rounded-xl border border-[var(--panel-border)] bg-[var(--panel-2)] p-4">
          <div className="mb-1 text-[10px] font-semibold uppercase tracking-wide text-[var(--text-faint)]">Executive Summary · AI-assisted</div>
          <p className="text-sm text-[var(--text-dim)]">{summary}</p>
        </div>
      )}

      {/* composite risk scorecard */}
      {scores && <CompanyScorecard scores={scores} />}

      {/* stat tiles */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 xl:grid-cols-6">
        <StatTile label="Market Cap" value={company.marketCap} icon="DollarSign" />
        <StatTile label="Ticker" value={company.ticker} icon="Hash" accent="#a78bfa" />
        <StatTile label={m.ceoTitle ? "Top executive" : "CEO"} value={m.ceo ?? "—"} icon="User" accent="#22d3ee"
          sub={m.ceoTitle ?? (m.ceoSince ? `since ${m.ceoSince}` : m.ceo ? undefined : "not reported")} />
        <StatTile label="Headquarters" value={m.hq ?? "—"} icon="MapPin" accent="#34d399" />
        <StatTile label="Employees" value={m.employees ?? "—"} icon="Users" accent="#f59e0b"
          sub={m.employeesAsOf ? `as of ${m.employeesAsOf}` : m.employees ? undefined : "not reported"} />
        <StatTile label="Founded" value={m.founded ?? "—"} icon="Calendar" accent="#f472b6" />
      </div>

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-3">
        {/* financials TTM */}
        <Panel title="Financial Trend (TTM, $B)" className="xl:col-span-2">
          {ttm.length ? (
            <ResponsiveContainer width="100%" height={260}>
              <LineChart data={ttm} margin={{ top: 6, right: 12, bottom: 0, left: -14 }}>
                <XAxis dataKey="period" tick={{ fill: "#8695ab", fontSize: 10 }} />
                <YAxis tick={{ fill: "#5b6a80", fontSize: 10 }} />
                <Tooltip contentStyle={{ background: "#0d1420", border: "1px solid #1e2a3d", borderRadius: 8, fontSize: 12 }} />
                <Legend wrapperStyle={{ fontSize: 11 }} />
                <Line type="monotone" dataKey="revenue" stroke="#3b82f6" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="profit" stroke="#34d399" strokeWidth={2} dot={false} />
                <Line type="monotone" dataKey="rnd" stroke="#f59e0b" strokeWidth={2} dot={false} />
              </LineChart>
            </ResponsiveContainer>
          ) : (
            <p className="text-sm text-[var(--text-faint)]">No financial series available.</p>
          )}
        </Panel>

        {/* segments */}
        <Panel title="Revenue by Segment">
          <div className="space-y-3">
            {m.segments?.length ? (
              m.segments.map((s) => (
                <div key={s.name}>
                  <div className="mb-1 flex justify-between text-xs">
                    <span>{s.name}</span>
                    <span className="text-[var(--text-dim)]">{s.share}%</span>
                  </div>
                  <div className="h-2 overflow-hidden rounded-full bg-[var(--panel-2)]">
                    <div className="h-full rounded-full bg-[var(--accent)]" style={{ width: `${s.share}%` }} />
                  </div>
                </div>
              ))
            ) : (
              <p className="text-xs text-[var(--text-faint)]">Segment revenue is not in our sources for this company yet.</p>
            )}
            {typeof m.healthScore === "number" && (
            <div className="mt-4 flex items-center justify-between border-t border-[var(--panel-border)] pt-3 text-xs">
              <span className="text-[var(--text-dim)]">Financial Health</span>
              <span className="font-semibold" style={{ color: m.healthScore >= 80 ? "var(--risk-low)" : m.healthScore >= 60 ? "var(--risk-med)" : "var(--risk-high)" }}>
                {m.healthScore}/100
              </span>
            </div>
            )}
          </div>
        </Panel>
      </div>

      {/* annual FY performance + historical spending — parsed from SEC XBRL / Yahoo filings */}
      {(perfSeries.length > 0 || spendSeries.length > 0) && (
        <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
          {perfSeries.length > 0 && (
            <Panel title="Annual Revenue & Net Income (FY, $B)" className={spendSeries.length === 0 ? "xl:col-span-2" : undefined}>
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={perfSeries} margin={{ top: 6, right: 12, bottom: 0, left: -14 }}>
                  <XAxis dataKey="year" tick={{ fill: "#8695ab", fontSize: 10 }} />
                  <YAxis tick={{ fill: "#5b6a80", fontSize: 10 }} />
                  <Tooltip contentStyle={{ background: "#0d1420", border: "1px solid #1e2a3d", borderRadius: 8, fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="revenue" name="Revenue" fill="#3b82f6" radius={[2, 2, 0, 0]} />
                  <Bar dataKey="netIncome" name="Net Income" fill="#34d399" radius={[2, 2, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
              <div className="mt-2 flex items-center justify-between border-t border-[var(--panel-border)] pt-2 text-xs">
                <span className="text-[var(--text-dim)]">Revenue CAGR ({revFirst?.year}–{revLast?.year})</span>
                {revCagr != null ? (
                  <span className="font-semibold" style={{ color: revCagr >= 0 ? "var(--pos)" : "var(--neg)" }}>
                    {revCagr >= 0 ? "+" : ""}{revCagr.toFixed(1)}%/yr
                  </span>
                ) : (
                  <span className="text-[var(--text-faint)]">—</span>
                )}
              </div>
            </Panel>
          )}
          {spendSeries.length > 0 && (
            <Panel title="Historical Spending, R&D & Acquisitions ($B)" className={perfSeries.length === 0 ? "xl:col-span-2" : undefined}>
              <ResponsiveContainer width="100%" height={220}>
                <BarChart data={spendSeries} margin={{ top: 6, right: 12, bottom: 0, left: -14 }}>
                  <XAxis dataKey="year" tick={{ fill: "#8695ab", fontSize: 10 }} />
                  <YAxis tick={{ fill: "#5b6a80", fontSize: 10 }} />
                  <Tooltip contentStyle={{ background: "#0d1420", border: "1px solid #1e2a3d", borderRadius: 8, fontSize: 12 }} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="rnd" name="R&D" fill="#f59e0b" radius={[2, 2, 0, 0]} />
                  <Bar dataKey="capex" name="Capex" fill="#3b82f6" radius={[2, 2, 0, 0]} />
                  <Bar dataKey="acquisitions" name="Acquisitions" fill="#a78bfa" radius={[2, 2, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
              <div className="mt-2 flex flex-wrap items-center gap-x-5 gap-y-1 border-t border-[var(--panel-border)] pt-2 text-xs">
                {history?.rnd?.at(-1) && (
                  <span>R&D <span className="font-semibold text-[#f59e0b]">${history.rnd.at(-1)!.val.toFixed(1)}B</span></span>
                )}
                {history?.capex?.at(-1) && (
                  <span>Capex <span className="font-semibold text-[#3b82f6]">${history.capex.at(-1)!.val.toFixed(1)}B</span></span>
                )}
                {latestAcq && (
                  <span>Acquisitions <span className="font-semibold text-[#a78bfa]">${latestAcq.val.toFixed(1)}B</span></span>
                )}
                <span className="ml-auto text-[10px] text-[var(--text-faint)]">Annual figures from {history?.source ?? "company filings"}.</span>
              </div>
            </Panel>
          )}
        </div>
      )}

      {/* Operations map worldwide — this company's facilities only.
          NB: do not let this comment start with the word "global" — ESLint
          reads such a block comment as a globals-declaration directive and
          reports every word in it as an unused variable. */}
      {facilities.length > 0 && (
        <Panel title={`Global Operations (${facilities.length} facilities)`}>
          <div className="grid grid-cols-1 gap-3 xl:grid-cols-[2fr_1fr]">
            <ManufacturingFootprint facilities={facilities} />
            <ul className="max-h-[340px] space-y-2 overflow-y-auto text-sm">
              {facilities.map((f) => (
                <li key={f.id} className="flex items-center justify-between gap-2 rounded-lg border border-[var(--panel-border)] bg-[var(--panel-2)] px-2.5 py-1.5">
                  <div className="min-w-0">
                    <div className="truncate text-xs font-medium">{f.name}</div>
                    <div className="text-[10px] text-[var(--text-faint)]">{f.city}, {f.country}</div>
                  </div>
                  <span className="shrink-0 text-[10px] capitalize text-[var(--text-dim)]">{f.type} · {f.status}</span>
                </li>
              ))}
            </ul>
          </div>
        </Panel>
      )}

      {/* supply-chain network — upstream suppliers / downstream customers */}
      <Panel title="Supply Chain Network">
        <SupplierNetwork company={company} edges={supplierEdges} filings={filingRelationships} />
      </Panel>

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
        {/* patents */}
        <Panel title="Patents & Innovation">
          {patent ? (
            <div>
              <div className="flex items-baseline gap-4">
                <div><div className="text-xl font-bold">{patent.total.toLocaleString()}</div><div className="text-[10px] text-[var(--text-faint)]">Total</div></div>
                <div><div className="text-xl font-bold">{patent.pending.toLocaleString()}</div><div className="text-[10px] text-[var(--text-faint)]">Pending</div></div>
              </div>
              <div className="mt-3 space-y-2">
                {patent.categories.map((c) => {
                  const max = Math.max(...patent.categories.map((x) => x.count), 1);
                  return (
                    <div key={c.name}>
                      <div className="mb-0.5 flex justify-between text-[11px]"><span>{c.name}</span><span className="text-[var(--text-dim)]">{c.count}</span></div>
                      <div className="h-1.5 overflow-hidden rounded-full bg-[var(--panel-2)]"><div className="h-full rounded-full bg-[var(--accent)]" style={{ width: `${(c.count / max) * 100}%` }} /></div>
                    </div>
                  );
                })}
              </div>
            </div>
          ) : (
            <p className="text-sm text-[var(--text-faint)]">No patent data.</p>
          )}
        </Panel>

        {/* news */}
        <Panel title="Recent News">
          {news.length ? <NewsFeed news={news} /> : <p className="text-sm text-[var(--text-faint)]">No recent company-specific news.</p>}
          {companyFeed.length > 6 && (
            <button type="button" onClick={() => setAllNewsShown((v) => !v)} className="mt-3 rounded border border-[var(--panel-border)] px-2 py-0.5 text-[11px] text-[var(--text-dim)] hover:text-[var(--text)]">
              {allNewsShown ? "Show latest 6" : `Show all ${companyFeed.length} stories`}
            </button>
          )}
        </Panel>
      </div>

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-2">
        {/* corporate structure & investments (Wikidata) */}
        <Panel title="Corporate Structure & Investments">
          {holdings && (holdings.parent || holdings.subsidiaries.length || holdings.investments.length) ? (
            <div className="space-y-3 text-sm">
              {holdings.parent && (
                <div>
                  <div className="mb-1 text-[11px] font-medium uppercase tracking-wide text-[var(--text-faint)]">Parent</div>
                  <CompanyLink name={holdings.parent} />
                </div>
              )}
              {holdings.subsidiaries.length > 0 && (
                <div>
                  <div className="mb-1 text-[11px] font-medium uppercase tracking-wide text-[var(--text-faint)]">Subsidiaries ({holdings.subsidiaries.length})</div>
                  <div className="flex flex-wrap gap-1.5">
                    {holdings.subsidiaries.map((s) => (
                      <span key={s} className="rounded-md border border-[var(--panel-border)] bg-[var(--panel-2)] px-2 py-0.5 text-[12px]"><CompanyLink name={s} /></span>
                    ))}
                  </div>
                </div>
              )}
              {holdings.investments.length > 0 && (
                <div>
                  <div className="mb-1 text-[11px] font-medium uppercase tracking-wide text-[var(--text-faint)]">Holdings & Investments ({holdings.investments.length})</div>
                  <div className="flex flex-wrap gap-1.5">
                    {holdings.investments.map((s) => (
                      <span key={s} className="rounded-md border border-[var(--panel-border)] bg-[var(--panel-2)] px-2 py-0.5 text-[12px]"><CompanyLink name={s} /></span>
                    ))}
                  </div>
                </div>
              )}
              <p className="pt-1 text-[10px] text-[var(--text-faint)]">Ownership links via Wikidata (parent, subsidiaries, owned entities).</p>
            </div>
          ) : (
            <p className="text-sm text-[var(--text-faint)]">No public ownership links recorded.</p>
          )}
        </Panel>

        {/* recent regulatory filings incl. M&A (SEC EDGAR 8-K items / Korea DART) */}
        <Panel title="Recent Filings & M&A">
          {filings.length ? (
            <ul className="divide-y divide-[var(--panel-border)] text-sm">
              {shownFilings.map((f, i) => (
                <li key={i} className="flex items-center justify-between gap-3 py-2">
                  <div className="min-w-0">
                    <div className="truncate">{f.label}</div>
                    <div className="text-[11px] text-[var(--text-faint)]">{f.form} · {f.date}</div>
                  </div>
                  {safeHref(f.href) && (
                    <Link href={safeHref(f.href)!} target="_blank" rel="noopener noreferrer" className="shrink-0 text-xs text-[var(--accent)] hover:underline">{f.form === "DART" ? "DART" : "EDGAR"} →</Link>
                  )}
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-[var(--text-faint)]">No regulatory filings on record (private, or a jurisdiction not yet wired).</p>
          )}
          {filings.length > 6 && (
            <button type="button" onClick={() => setAllFilingsShown((v) => !v)} className="mt-2 rounded border border-[var(--panel-border)] px-2 py-0.5 text-[11px] text-[var(--text-dim)] hover:text-[var(--text)]">
              {allFilingsShown ? "Show latest 6" : `Show all ${filings.length} filings`}
            </button>
          )}
        </Panel>
      </div>
    </div>
  );
}

/** Where the company details came from, with retrieval date (#82). */
function MetaSource({ m }: { m: CompanyMeta }) {
  if (!m.source) return <p className="mt-1 text-[10px] text-[var(--text-faint)]">{m.note ?? "No public company profile found."}</p>;
  return (
    <p className="mt-1 text-[10px] text-[var(--text-faint)]">
      Company details: {m.source}
      {m.qid && (
        <>
          {" "}(<a href={`https://www.wikidata.org/wiki/${m.qid}`} target="_blank" rel="noopener noreferrer" className="hover:underline">{m.qid}</a>)
        </>
      )}
      {m.retrieved && <> · retrieved {m.retrieved}</>}
      {m.website && safeHref(m.website) && (
        <> · <a href={safeHref(m.website)!} target="_blank" rel="noopener noreferrer" className="text-[var(--accent)] hover:underline">{m.website.replace(/^https?:\/\/(www\.)?/, "").replace(/\/$/, "")}</a></>
      )}
    </p>
  );
}
