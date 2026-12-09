import type { Metadata } from "next";
import { Suspense } from "react";

import { CalendarMonth } from "@/components/obligations/CalendarMonth";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { requestToday } from "@/lib/today";
import type { CalendarMonth as CalendarData } from "@/lib/obligations";
import { obligationsGet } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "Calendar" };

async function Loader({ searchParams }: { searchParams: Promise<{ month?: string }> }) {
  const { month } = await searchParams;
  const wanted = month ?? (await requestToday()).slice(0, 7);
  const data = await obligationsGet<CalendarData>("/upcoming/calendar", { month: wanted });
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load the calendar">
        Use a month like 2026-12, or try again in a moment.
      </Alert>
    );
  }
  return <CalendarMonth data={data} />;
}

export default function CalendarPage({ searchParams }: { searchParams: Promise<{ month?: string }> }) {
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">Calendar</h1>
      <Suspense fallback={<Skeleton label="Loading the calendar" rows={5} />}>
        <Loader searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
