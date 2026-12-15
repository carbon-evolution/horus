"use client";
import Link from "next/link";
import { useIndustry, useDirectory } from "@/lib/industry-context";
import { resolveCompany } from "@/lib/company-directory";
import { INDUSTRY_LABEL } from "@/lib/types";

// Render a company name as a link to its detail page when the name matches a
// tracked company: in the current industry, else in the industry that tracks it
// (#76, marked with that industry). Otherwise plain text. This is the shared
// interlink used across tables/feeds so any company is one click away.
export function CompanyLink({ name, className = "" }: { name: string; className?: string }) {
  const industry = useIndustry();
  const directory = useDirectory();
  const hit = resolveCompany(name, industry, directory);
  if (!hit) return <span className={className}>{name}</span>;
  return (
    <Link
      href={hit.href}
      title={hit.crossIndustry ? `Tracked under ${INDUSTRY_LABEL[hit.industry]}` : undefined}
      className={`text-[var(--accent)] hover:underline ${className}`}
    >
      {name}
      {hit.crossIndustry && <span className="ml-1 text-[9px] uppercase text-[var(--text-faint)]">{INDUSTRY_LABEL[hit.industry]}</span>}
    </Link>
  );
}
