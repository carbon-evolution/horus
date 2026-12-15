"use client";
import { useMemo, useState } from "react";
import { useIndustry } from "@/lib/industry-context";
import { INDUSTRY_LABEL, type Deal } from "@/lib/types";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { StatTile } from "@/components/ui/StatTile";
import { AiInsight } from "@/components/ui/AiInsight";
import { DealsTable, DealParties, Evidence } from "@/components/dashboard/DealsTable";
import { PartnershipNetwork } from "./PartnershipNetwork";

const TYPE_COLORS = ["#38bdf8", "#a78bfa", "#34d399", "#f59e0b", "#f472b6", "#22d3ee", "#a3e635", "#fb923c", "#94a3b8"];
const FINANCING = "Financing";
const fmtB = (v: number) => (v >= 1e9 ? `$${(v / 1e9).toFixed(1)}B` : `$${(v / 1e6).toFixed(0)}M`);

/** Deals & partnerships from filings and deal headlines (#86); nothing curated. */
export function CompaniesDeals({ deals }: { deals: Deal[] }) {
  const industry = useIndustry();
  const [evidence, setEvidence] = useState<"all" | "filing" | "news">("all");
  const [type, setType] = useState<string>("all");

  const shown = useMemo(
    () => deals.filter((d) => (evidence === "all" || (d.evidence ?? "filing") === evidence) && (type === "all" || d.type === type)),
    [deals, evidence, type],
  );
  const types = useMemo(() => {
    const m = new Map<string, { count: number; value: number }>();
    for (const d of deals) {
      const t = m.get(d.type) ?? { count: 0, value: 0 };
      t.count += 1; t.value += d.valueUsd ?? 0;
      m.set(d.type, t);
    }
    return [...m.entries()].map(([t, v]) => ({ type: t, ...v })).sort((a, b) => b.count - a.count);
  }, [deals]);
  const colors = Object.fromEntries(types.map((t, i) => [t.type, TYPE_COLORS[i % TYPE_COLORS.length]]));

  const nonFin = deals.filter((d) => d.type !== FINANCING);
  const disclosed = nonFin.filter((d) => d.valueUsd != null);
  const dealValue = disclosed.reduce((s, d) => s + (d.valueUsd ?? 0), 0);
  const financing = deals.filter((d) => d.type === FINANCING).reduce((s, d) => s + (d.valueUsd ?? 0), 0);
  const fromFilings = deals.filter((d) => d.evidence !== "news").length;
  const biggest = [...disclosed].sort((a, b) => (b.valueUsd ?? 0) - (a.valueUsd ?? 0))[0];
  const withCp = nonFin.filter((d) => d.counterparty).length;

  const summary = deals.length
    ? `${deals.length} deals and agreements in the last 12 months across ${INDUSTRY_LABEL[industry]}: ${fromFilings} from the companies' own filings (SEC 8-K, Korea DART), ${deals.length - fromFilings} from deal headlines. ` +
      (biggest ? `The largest disclosed is ${biggest.parties} (${biggest.value}, ${biggest.type.toLowerCase()}, ${biggest.date}). ` : "") +
      `${nonFin.length - disclosed.length} of ${nonFin.length} non-financing deals do not state a value. ` +
      (financing ? `Debt and equity financing adds ${fmtB(financing)} (shown separately; not a deal with a partner).` : "")
    : `No deals found in filings or deal headlines for ${INDUSTRY_LABEL[industry]} in the last 12 months.`;

  const chip = (on: boolean) =>
    `rounded-full border px-2.5 py-0.5 text-[11px] transition-colors ${on ? "border-[var(--accent)]/60 bg-[var(--accent)]/15 text-[var(--accent)]" : "border-[var(--panel-border)] text-[var(--text-dim)] hover:text-[var(--text)]"}`;

  return (
    <div className="space-y-3">
      <PageHeader title="Deals & Partnerships" subtitle={`${INDUSTRY_LABEL[industry]} · agreements, investments, acquisitions and financing from filings and news · last 12 months`} />

      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        <StatTile label="Deals & agreements" value={deals.length} icon="Handshake" accent="#38bdf8" sub={`${fromFilings} from filings`} />
        <StatTile label="Disclosed deal value" value={dealValue ? fmtB(dealValue) : "—"} icon="TrendingUp" accent="#34d399" sub={`${disclosed.length} of ${nonFin.length} state a value`} />
        <StatTile label="Financing raised" value={financing ? fmtB(financing) : "—"} icon="Landmark" accent="#a78bfa" sub="notes, loans, equity offerings" />
        <StatTile label="Named counterparties" value={withCp} icon="Users" accent="#f59e0b" sub="excl. financing" />
      </div>

      <AiInsight text={summary} />

      <div className="flex flex-wrap items-center gap-1.5">
        {(["all", "filing", "news"] as const).map((e) => (
          <button key={e} onClick={() => setEvidence(e)} className={chip(evidence === e)}>
            {e === "all" ? "All evidence" : e === "filing" ? "Filings" : "News"}
          </button>
        ))}
        <span className="mx-1 h-4 w-px bg-[var(--panel-border)]" />
        <button onClick={() => setType("all")} className={chip(type === "all")}>All types</button>
        {types.map((t) => (
          <button key={t.type} onClick={() => setType(t.type)} className={chip(type === t.type)}>
            <span className="mr-1 inline-block h-2 w-2 rounded-sm" style={{ background: colors[t.type] }} />
            {t.type} <span className="text-[var(--text-faint)]">{t.count}</span>
          </button>
        ))}
      </div>

      <div className="grid grid-cols-1 gap-3 xl:grid-cols-3">
        <Panel title="Partnership Network (named counterparties)" className="xl:col-span-2">
          <PartnershipNetwork deals={shown.filter((d) => d.type !== FINANCING)} typeColors={colors} />
        </Panel>

        <Panel title="Deal Timeline" className="xl:col-span-1" bodyClassName="max-h-[420px] overflow-y-auto">
          {shown.length ? (
            <ol className="relative space-y-3 border-l border-[var(--panel-border)] pl-4">
              {shown.map((d, i) => (
                <li key={i} className="relative">
                  <span className="absolute top-1 -left-[21px] h-2.5 w-2.5 rounded-full" style={{ background: colors[d.type] ?? "#38bdf8" }} />
                  <div className="flex items-baseline justify-between gap-2 text-xs">
                    <DealParties d={d} />
                    <span className="shrink-0 tabular-nums font-semibold text-[var(--accent)]">{d.value}</span>
                  </div>
                  <div className="mt-0.5 text-[11px] text-[var(--text-dim)]">{d.type} · {d.description}</div>
                  <div className="mt-0.5 flex items-center gap-2 text-[10px] text-[var(--text-faint)]">
                    <span className="tabular-nums">{d.date}</span>
                    <Evidence d={d} />
                  </div>
                </li>
              ))}
            </ol>
          ) : (
            <p className="text-sm text-[var(--text-faint)]">No deals match these filters.</p>
          )}
        </Panel>
      </div>

      <Panel title={`Deal Matrix (${shown.length})`} bodyClassName="overflow-x-auto">
        <DealsTable deals={shown} />
      </Panel>
      <p className="text-[10px] text-[var(--text-faint)]">
        Filings: SEC 8-K Items 1.01 / 1.02 / 2.01 read from the filing text, Korea DART major-event reports, and agreements named in SEC filings.
        News: headlines where the company is a party to the stated deal. Values are shown only when the source states them.
      </p>
    </div>
  );
}
