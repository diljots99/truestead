import { cookies } from "next/headers";
import { Suspense } from "react";

import { Money } from "@/components/Money";
import { HorizonLinks } from "@/components/obligations/HorizonLinks";
import { FilteredUpcoming } from "@/components/obligations/FilteredUpcoming";
import { UpcomingTable } from "@/components/obligations/UpcomingTable";
import { Alert } from "@/components/ui/Alert";
import { PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import { householdToday } from "@/lib/dates";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";
import type { UpcomingList } from "@/lib/obligations";
import { obligationsGet } from "@/lib/obligationsApi";

type Show = "due" | "paid" | "all";

async function UpcomingView({ horizon, show = "due" }: { horizon: number; show?: "due" | "paid" | "all" }) {
  const data = await obligationsGet<UpcomingList>("/upcoming", { horizon_days: String(horizon), ...(show === "paid" ? { status: "paid" } : {}) });
  const more = show === "all" ? await obligationsGet<UpcomingList>("/upcoming", { horizon_days: String(horizon), status: "paid" }) : null;
  if (data && more) data.items = [...data.items, ...more.items.filter((m) => !data.items.some((d) => d.id === m.id))];
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load what is coming up">
        Try again in a moment.
      </Alert>
    );
  }
  const newDesign = isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value);
  return (
    <div className="space-y-4">
      <HorizonLinks current={horizon} />
      <p className="text-fg-secondary">
        Known so far: <Money value={data.known_total} />
        {data.unknown_amount_count > 0
          ? `, plus ${data.unknown_amount_count} ${data.unknown_amount_count === 1 ? "bill" : "bills"} with no amount yet`
          : ""}
      </p>
      {newDesign ? <FilteredUpcoming items={data.items} today={householdToday()} show={show} /> : <UpcomingTable items={data.items} />}
    </div>
  );
}

async function Horizon({ searchParams, show }: { searchParams: Promise<{ horizon_days?: string }>; show: Show }) {
  const { horizon_days } = await searchParams;
  const days = Number(horizon_days);
  return <UpcomingView horizon={[7, 30, 90].includes(days) ? days : 30} show={show} />;
}

const TITLES: Record<Show, [string, string]> = {
  due: ["Bills to pay", "What you owe to billers. Open a bill for every detail; payments are matched on the bill."],
  paid: ["Paid bills", "Bills that a payment has been matched to."],
  all: ["All bills", "Every bill, paid or not."],
};

/** The Bills screens: to pay, paid and all, in the prototype's grouped list. */
export function UpcomingScreen({
  searchParams,
  show = "due",
}: {
  searchParams: Promise<{ horizon_days?: string }>;
  show?: Show;
}) {
  return (
    <div className="space-y-6">
      <ScreenHeading show={show} />
      <Suspense fallback={<Skeleton label="Loading what is coming up" rows={4} />}>
        <Horizon searchParams={searchParams} show={show} />
      </Suspense>
    </div>
  );
}

async function ScreenHeading({ show }: { show: Show }) {
  const newDesign = isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value);
  if (!newDesign) return <h1 className="font-serif text-3xl font-semibold">Coming up</h1>;
  return <PageHeader title={TITLES[show][0]} description={TITLES[show][1]} />;
}
