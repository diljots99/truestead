import type { Metadata } from "next";

import { UpcomingScreen } from "@/components/obligations/UpcomingScreen";

export const metadata: Metadata = { title: "Paid bills" };

export default function Page({ searchParams }: { searchParams: Promise<{ horizon_days?: string }> }) {
  return <UpcomingScreen searchParams={searchParams} show="paid" />;
}
