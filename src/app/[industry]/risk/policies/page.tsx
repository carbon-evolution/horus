import { PoliciesView } from "@/components/risk/PoliciesView";
import { getPolicies, getRegNotices } from "@/lib/provider";
import type { Industry } from "@/lib/types";

export default async function Page({ params }: { params: Promise<{ industry: Industry }> }) {
  const { industry } = await params;
  const [policies, notices] = await Promise.all([getPolicies(industry), getRegNotices(industry)]);
  return <PoliciesView policies={policies} notices={notices} />;
}
