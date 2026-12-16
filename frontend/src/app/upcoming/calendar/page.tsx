import type { Metadata } from "next";
import { Suspense } from "react";

import { BillsHeader } from "@/components/bills/BillsHeader";
import { CalendarList } from "@/components/bills/CalendarList";
import { CalendarMonth } from "@/components/obligations/CalendarMonth";
import { HorizonLinks } from "@/components/obligations/HorizonLinks";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import type { CalendarMonth as CalendarData, UpcomingItem } from "@/lib/obligations";
import { householdPeople, obligationsGet, obligationsGetAll } from "@/lib/obligationsApi";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Calendar" };

type Search = Promise<{ month?: string; horizon_days?: string }>;

const AHEAD = [7, 30, 90, 365];

function Failed() {
  return (
    <Alert tone="danger" title="Couldn't load the calendar">
      Use a month like 2026-12, or try again in a moment.
    </Alert>
  );
}

async function MonthLoader({ searchParams }: { searchParams: Search }) {
  const { month } = await searchParams;
  const wanted = month ?? (await requestToday()).slice(0, 7);
  const data = await obligationsGet<CalendarData>("/upcoming/calendar", { month: wanted });
  return data ? <CalendarMonth data={data} /> : <Failed />;
}

async function AheadLoader({ searchParams }: { searchParams: Search }) {
  const days = Number((await searchParams).horizon_days);
  const horizon = AHEAD.includes(days) ? days : 90;
  const items = await obligationsGetAll<UpcomingItem>("/upcoming", { horizon_days: String(horizon) });
  if (!items) return <Failed />;
  return (
    <div className="space-y-4">
      <HorizonLinks current={horizon} base="/upcoming/calendar" options={AHEAD} />
      <CalendarList items={items} />
    </div>
  );
}

export default async function CalendarPage({ searchParams }: { searchParams: Search }) {
  const newDesign = await newDesignOn();
  return (
    <div className="space-y-6">
      {newDesign ? (
        <BillsHeader title="Calendar" people={await householdPeople()} />
      ) : (
        <h1 className="font-serif text-3xl font-semibold">Calendar</h1>
      )}
      <Suspense fallback={<Skeleton label="Loading the calendar" rows={5} />}>
        {newDesign ? <AheadLoader searchParams={searchParams} /> : <MonthLoader searchParams={searchParams} />}
      </Suspense>
    </div>
  );
}
