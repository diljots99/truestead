import type { Metadata } from "next";

import { ComingSoon } from "@/components/shell/ComingSoon";

const TITLES: Record<string, string> = {
  payments: "Payments",
  insights: "Insights",
  "full-picture": "The full picture report",
  owners: "Owner, holder and payer",
  logs: "Vehicle and appliance logs",
  access: "Users and access",
};

export const metadata: Metadata = { title: "Coming soon" };

export default async function Page({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return <ComingSoon title={TITLES[slug] ?? "This page"} />;
}
