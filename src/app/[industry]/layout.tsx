import { notFound } from "next/navigation";
import { INDUSTRIES, type Industry } from "@/lib/types";
import { getCompanies } from "@/lib/provider";
import { IndustryProvider } from "@/lib/industry-context";
import { AppShell } from "@/components/layout/AppShell";

// No generateStaticParams: these routes read the live DB, so they render
// dynamically on demand. notFound() below rejects unknown industries.

export default async function IndustryLayout({
  children,
  params,
}: {
  children: React.ReactNode;
  params: Promise<{ industry: string }>;
}) {
  const { industry } = await params;
  if (!INDUSTRIES.includes(industry as Industry)) notFound();
  // Every industry's tracked companies, so names link across Industry Focus (#76).
  const all = await Promise.all(INDUSTRIES.map(async (i) => ({ i, list: await getCompanies(i) })));
  const companies = all.find((x) => x.i === industry)!.list;
  const directory = all.flatMap(({ i, list }) => list.map((c) => ({ name: c.name, id: c.id, industry: i })));
  return (
    <IndustryProvider industry={industry as Industry} companies={companies} directory={directory}>
      <AppShell>{children}</AppShell>
    </IndustryProvider>
  );
}
