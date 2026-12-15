"use client";
import { useIndustry } from "@/lib/industry-context";
import { INDUSTRY_LABEL, type Policy, type RegNotice } from "@/lib/types";
import { safeHref } from "@/lib/safe-href";
import { PageHeader } from "@/components/ui/PageHeader";
import { Panel } from "@/components/ui/Panel";
import { RiskBadge } from "@/components/ui/RiskBadge";

// Draft technical regulations other WTO members notified for our products (ePing, #106).
function RegNoticesPanel({ notices }: { notices: RegNotice[] }) {
  if (!notices.length) return null;
  const today = new Date().toISOString().slice(0, 10);
  const open = notices.filter((n) => n.commentDeadline && n.commentDeadline >= today).length;
  return (
    <Panel title="Product Regulations Notified to the WTO" bodyClassName="overflow-x-auto" action={`WTO ePing · ${notices.length} in 12 months · ${open} open for comment`}>
      <table className="w-full text-sm">
        <thead>
          <tr className="text-left text-[11px] text-[var(--text-dim)]">
            <th className="pb-2 font-medium">Regulation</th>
            <th className="pb-2 font-medium">Member</th>
            <th className="pb-2 font-medium">HS</th>
            <th className="pb-2 font-medium">Notified</th>
            <th className="pb-2 font-medium">Comments until</th>
          </tr>
        </thead>
        <tbody>
          {notices.map((n) => {
            const href = n.url ? safeHref(n.url) : null;
            const isOpen = !!n.commentDeadline && n.commentDeadline >= today;
            return (
              <tr key={n.id} className="border-t border-[var(--panel-border)] align-top">
                <td className="max-w-md py-2.5">
                  <div className="font-medium">{href ? <a href={href} target="_blank" rel="noopener noreferrer" className="hover:underline">{n.title || n.symbol}</a> : (n.title || n.symbol)}</div>
                  <div className="mt-0.5 text-xs text-[var(--text-dim)]">{n.products || n.summary}</div>
                  <div className="mt-0.5 text-[10px] text-[var(--text-faint)]">{n.symbol}{n.type ? ` · ${n.type}` : ""}</div>
                </td>
                <td className="py-2.5 whitespace-nowrap text-[var(--text-dim)]">{n.member}</td>
                <td className="py-2.5 text-[11px] tabular-nums text-[var(--text-dim)]">{n.hsCodes.slice(0, 3).join(", ")}</td>
                <td className="py-2.5 whitespace-nowrap tabular-nums text-[var(--text-faint)]">{n.date ?? "—"}</td>
                <td className="py-2.5 whitespace-nowrap tabular-nums" style={{ color: isOpen ? "var(--pos)" : "var(--text-faint)" }}>
                  {n.commentDeadline ?? "—"}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
      <p className="mt-2 text-[10px] text-[var(--text-faint)]">
        Draft technical regulations (TBT) covering the products and materials this industry tracks, as notified by WTO members. Not scored for severity.
      </p>
    </Panel>
  );
}

export function PoliciesView({ policies: allPolicies, notices = [] }: { policies: Policy[]; notices?: RegNotice[] }) {
  const industry = useIndustry();
  const policies = [...allPolicies].sort((a, b) => b.date.localeCompare(a.date));

  return (
    <div className="space-y-3">
      <PageHeader title="Policies & Laws" subtitle={`${INDUSTRY_LABEL[industry]} · regulatory measures affecting tracked companies and materials`} />
      <Panel title="Regulatory Tracker" bodyClassName="overflow-x-auto" action="US Federal Register">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left text-[11px] text-[var(--text-dim)]">
              <th className="pb-2 font-medium">Measure</th>
              <th className="pb-2 font-medium">Authority</th>
              <th className="pb-2 font-medium">Region</th>
              <th className="pb-2 font-medium">Date</th>
              <th className="pb-2 font-medium">Targets</th>
              <th className="pb-2 text-right font-medium">Severity</th>
            </tr>
          </thead>
          <tbody>
            {policies.map((p) => (
              <tr key={p.id} className="border-t border-[var(--panel-border)] align-top">
                <td className="max-w-md py-2.5">
                  <div className="font-medium">{p.title}</div>
                  <div className="mt-0.5 text-xs text-[var(--text-dim)]">{p.summary}</div>
                </td>
                <td className="py-2.5 whitespace-nowrap text-[var(--text-dim)]">{p.authority}</td>
                <td className="py-2.5 whitespace-nowrap text-[var(--text-dim)]">{p.region}</td>
                <td className="py-2.5 whitespace-nowrap tabular-nums text-[var(--text-faint)]">{p.date}</td>
                <td className="py-2.5">
                  <div className="flex max-w-48 flex-wrap gap-1">
                    {p.targets.map((t) => (
                      <span key={t} className="rounded-full border border-[var(--panel-border)] bg-[var(--panel-2)] px-2 py-0.5 text-[10px] text-[var(--text-dim)]">{t}</span>
                    ))}
                  </div>
                </td>
                <td className="py-2.5 text-right"><RiskBadge level={p.severity} /></td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>
      <RegNoticesPanel notices={notices} />
    </div>
  );
}
