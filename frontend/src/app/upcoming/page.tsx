import type { Metadata } from "next";

import { UpcomingScreen } from "@/components/obligations/UpcomingScreen";

export const metadata: Metadata = { title: "Coming up" };

export default function UpcomingPage({ searchParams }: { searchParams: Promise<{ horizon_days?: string }> }) {
  return <UpcomingScreen searchParams={searchParams} />;
}
