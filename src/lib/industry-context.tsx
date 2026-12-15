"use client";
import { createContext, useContext } from "react";
import type { Company, Industry } from "@/lib/types";
import type { DirectoryEntry } from "@/lib/company-directory";

interface IndustryCtx {
  industry: Industry;
  companies: Company[];
  directory?: DirectoryEntry[]; // tracked companies of every industry (#76)
}
const Ctx = createContext<IndustryCtx | null>(null);

export function IndustryProvider({
  industry, companies, directory, children,
}: IndustryCtx & { children: React.ReactNode }) {
  return <Ctx.Provider value={{ industry, companies, directory }}>{children}</Ctx.Provider>;
}

export function useIndustry(): Industry {
  const c = useContext(Ctx);
  if (!c) throw new Error("useIndustry must be used within IndustryProvider");
  return c.industry;
}
export function useCompanies(): Company[] {
  const c = useContext(Ctx);
  if (!c) throw new Error("useCompanies must be used within IndustryProvider");
  return c.companies;
}

export function useDirectory(): DirectoryEntry[] {
  const c = useContext(Ctx);
  if (!c) throw new Error("useDirectory must be used within IndustryProvider");
  return c.directory ?? c.companies.map((co) => ({ name: co.name, id: co.id, industry: c.industry }));
}
