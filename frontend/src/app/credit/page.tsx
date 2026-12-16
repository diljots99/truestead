import Link from "next/link";
import type { Metadata } from "next";
import { Suspense } from "react";

import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { bureauLabel, flagLabel, scaleText, scoreText, type Score } from "@/lib/credit";
import { creditGet } from "@/lib/creditApi";
import { displayDate } from "@/lib/dates";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { CreditOverviewScreen } from "@/components/wealth/CreditScreens";
import type { AccountRow } from "@/lib/credit";

export const metadata: Metadata = { title: "Credit" };

interface Overview {
  members: {
    member_id: string;
    display_name: string;
    latest: { bureau: string; report_id: string; report_date: string; score: Score; age_days: number }[];
    open_flags_by_kind: Record<string, number>;
    open_disputes: number;
    reports_in_review: number;
    next_refresh_due: string | null;
  }[];
}

async function View() {
  const data = await creditGet<Overview>("/overview");
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your credit overview">
        Try again in a moment.
      </Alert>
    );
  }
  if (data.members.length === 0) {
    return <p className="text-fg-secondary">No credit reports yet. Add one from Reports.</p>;
  }
  if (await newDesignOn()) {
    const accounts = await Promise.all(
      data.members.map(async (m) => {
        const latest = m.latest[0];
        const res = latest ? await creditGet<{ accounts: AccountRow[] }>(`/reports/${latest.report_id}/accounts`) : null;
        return { member: m.display_name, rows: res?.accounts ?? [] };
      }),
    );
    return <CreditOverviewScreen overview={data} accounts={accounts.filter((a) => a.rows.length > 0)} />;
  }
  return (
    <ul className="space-y-3">
      {data.members.map((m) => (
        <li key={m.member_id} className="rounded-card border border-line-subtle bg-surface p-4">
          <h2 className="text-lg font-semibold">{m.display_name}</h2>
          {m.latest.length === 0 ? <p className="text-fg-secondary">No report recorded yet.</p> : null}
          <ul className="mt-2 space-y-1 text-sm">
            {m.latest.map((l) => (
              <li key={l.report_id}>
                <Link className="text-fg-link underline" href={`/credit/reports/${l.report_id}`}>
                  {bureauLabel(l.bureau)}
                </Link>
                : {scoreText(l.score)} {scaleText(l.score)}, report of {displayDate(l.report_date)}
              </li>
            ))}
          </ul>
          {Object.entries(m.open_flags_by_kind).map(([kind, n]) => (
            <p key={kind} className="text-sm">
              {flagLabel(kind)}: {n}
            </p>
          ))}
          <p className="mt-1 text-sm text-fg-secondary">
            {m.open_disputes} open dispute{m.open_disputes === 1 ? "" : "s"}
            {m.next_refresh_due ? `. Next report due ${displayDate(m.next_refresh_due)}` : ""}
          </p>
        </li>
      ))}
    </ul>
  );
}

export default async function Page() {
  if (await newDesignOn()) {
    return (
      <Suspense fallback={<Skeleton label="Loading credit overview" rows={3} />}>
        <View />
      </Suspense>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Credit</h1>
      <p className="max-w-reading text-fg-secondary">
        Scores from the reports you upload, checked against your own records. Truestead never connects to a
        bureau and never changes a record for you.
      </p>
      <Suspense fallback={<Skeleton label="Loading credit overview" rows={3} />}>
        <View />
      </Suspense>
    </div>
  );
}
