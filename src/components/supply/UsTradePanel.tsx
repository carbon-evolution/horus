"use client";
import { LineChart, Line, ResponsiveContainer, YAxis } from "recharts";
import type { UsTradeCountry } from "@/lib/types";
import { safeHref } from "@/lib/safe-href";
import { Panel } from "@/components/ui/Panel";

const fmtB = (m: number) => `${m < 0 ? "−" : ""}$${(Math.abs(m) / 1000).toFixed(1)}B`;

// US goods trade with the countries that matter to this industry (US Census Bureau, #102).
export function UsTradePanel({ rows }: { rows: UsTradeCountry[] }) {
  if (!rows.length) return null;
  const latest = rows[0].latestMonth;
  return (
    <Panel title="US Goods Trade with Key Countries" bodyClassName="overflow-x-auto" action={`US Census Bureau · through ${latest}`}>
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-[11px] text-[var(--text-dim)]">
            <th className="pb-2 pr-3 font-medium">Country</th>
            <th className="pb-2 pr-3 text-right font-medium">Imports (latest month)</th>
            <th className="pb-2 pr-3 text-right font-medium">Exports (latest month)</th>
            <th className="pb-2 pr-3 text-right font-medium">Balance, last full year</th>
            <th className="pb-2 font-medium">US imports, 24 months</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => {
            const m = r.months[r.months.length - 1];
            const href = safeHref(r.url);
            const bal = r.yearTotals?.balance;
            return (
              <tr key={r.country} className="border-t border-[var(--panel-border)]">
                <td className="py-2 pr-3 font-medium">
                  {href ? <a href={href} target="_blank" rel="noopener noreferrer" className="hover:underline">{r.country}</a> : r.country}
                </td>
                <td className="py-2 pr-3 text-right tabular-nums">{fmtB(m.imports)}</td>
                <td className="py-2 pr-3 text-right tabular-nums text-[var(--text-dim)]">{fmtB(m.exports)}</td>
                <td className="py-2 pr-3 text-right tabular-nums" style={{ color: bal == null ? undefined : bal < 0 ? "var(--neg)" : "var(--pos)" }}>
                  {bal == null ? "—" : `${fmtB(bal)} (${r.lastFullYear})`}
                </td>
                <td className="w-40 py-1">
                  <div className="h-8 w-40">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={r.months}>
                        <YAxis hide domain={["dataMin", "dataMax"]} />
                        <Line type="monotone" dataKey="imports" stroke="#38bdf8" strokeWidth={1.5} dot={false} isAnimationActive={false} />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="mt-2 text-[10px] text-[var(--text-faint)]">
        Goods only, nominal US dollars, not seasonally adjusted. Countries: where tracked companies have facilities and where tracked materials are produced. Negative balance = the US imports more than it exports.
      </p>
    </Panel>
  );
}
