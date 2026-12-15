"use client";
import type { Deal } from "@/lib/types";
import { useFocus, focusDim } from "@/lib/focus";
import { safeHref } from "@/lib/safe-href";
import { CompanyLink } from "@/components/ui/CompanyLink";

/** Evidence badge: the company's own filing, or a news report. */
export function Evidence({ d }: { d: Deal }) {
  const href = safeHref(d.url ?? "");
  const filing = d.evidence !== "news";
  const label = d.source ?? (filing ? "Filing" : "News");
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap text-[10px]">
      <span className="rounded px-1 py-0.5 font-semibold uppercase" style={{ background: filing ? "#34d39922" : "#f59e0b22", color: filing ? "#34d399" : "#f59e0b" }}>
        {filing ? "filing" : "news"}
      </span>
      {href ? <a href={href} target="_blank" rel="noopener noreferrer" className="text-[var(--accent)] hover:underline">{label}</a> : <span className="text-[var(--text-faint)]">{label}</span>}
    </span>
  );
}

export function DealParties({ d }: { d: Deal }) {
  const [a, b] = d.parties.split("↔").map((x) => x.trim());
  return (
    <span className="whitespace-nowrap font-medium">
      <CompanyLink name={a} />
      {b && <> <span className="text-[var(--text-faint)]">↔</span> <CompanyLink name={b} /></>}
    </span>
  );
}

export function DealsTable({ deals, limit }: { deals: Deal[]; limit?: number }) {
  const { active, matchesText } = useFocus();
  const rows = limit ? deals.slice(0, limit) : deals;
  if (!rows.length) return <p className="text-sm text-[var(--text-faint)]">No deals found in filings or news for the last 12 months.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-[11px] text-[var(--text-dim)]">
            <th className="pb-2 pr-4 font-medium">Date</th>
            <th className="pb-2 font-medium">Companies</th>
            <th className="pb-2 font-medium">Deal Type</th>
            <th className="pb-2 pr-4 text-right font-medium">Value</th>
            <th className="pb-2 pl-4 font-medium">Description</th>
            <th className="pb-2 pl-4 font-medium">Source</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((d, i) => (
            <tr key={i} className={`border-t border-[var(--panel-border)] align-top transition-opacity ${focusDim(active, matchesText(d.parties))}`}>
              <td className="py-2 pr-4 whitespace-nowrap text-[var(--text-dim)] tabular-nums">{d.date}</td>
              <td className="py-2"><DealParties d={d} /></td>
              <td className="py-2 whitespace-nowrap text-[var(--text-dim)]">{d.type}</td>
              <td className="py-2 pr-4 whitespace-nowrap text-right tabular-nums">{d.value}</td>
              <td className="py-2 pl-4 text-[12px] text-[var(--text-dim)]">{d.description}</td>
              <td className="py-2 pl-4"><Evidence d={d} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
