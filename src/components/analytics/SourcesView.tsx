"use client";
import type { SourceInfo } from "@/lib/types";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";

const STATUS_COLOR = {
  healthy: "var(--risk-low)", degraded: "var(--risk-med)", offline: "var(--risk-high)",
  pending: "var(--text-faint)", curated: "var(--text-dim)",
} as const;

export function SourcesView({ sources }: { sources: SourceInfo[] }) {
  return (
    <div className="space-y-3">
      <PageHeader title="Data Sources" subtitle="Lineage of every feed powering the platform — all free and open" />
      <Panel title="Feed Registry" bodyClassName="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-[11px] text-[var(--text-dim)]">
              <th className="pb-2 font-medium">Source</th>
              <th className="pb-2 font-medium">Provides</th>
              <th className="pb-2 font-medium">Cadence</th>
              <th className="pb-2 font-medium">Last Sync</th>
              <th className="pb-2 text-right font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {sources.map((s) => (
              <tr key={s.name} className="border-t border-[var(--panel-border)]">
                <td className="py-2.5 font-medium">
                  {s.name}
                  {s.free && <span className="ml-2 rounded bg-[var(--pos)]/10 px-1.5 py-0.5 text-[10px] text-[var(--pos)]">FREE</span>}
                </td>
                <td className="py-2.5 text-[var(--text-dim)]">{s.provides}</td>
                <td className="py-2.5 whitespace-nowrap text-[var(--text-dim)]">{s.cadence}</td>
                <td className="py-2.5 whitespace-nowrap tabular-nums text-[var(--text-faint)]" title={s.lastSyncAt ?? s.note ?? undefined}>{s.lastSync}</td>
                <td className="py-2.5 text-right">
                  <span className="inline-flex items-center gap-1.5 text-xs capitalize" style={{ color: STATUS_COLOR[s.status] }}>
                    <span className="h-2 w-2 rounded-full" style={{ background: STATUS_COLOR[s.status] }} />
                    {s.status}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="mt-3 text-[11px] text-[var(--text-faint)]">
          Computed after each ETL run: last sync is the newest write to the datasets a source feeds (approximate where several sources share a dataset); healthy = within twice its cadence, degraded = older, offline = no data, pending = API key not configured, curated = hand-maintained reference data.
        </p>
      </Panel>
    </div>
  );
}
