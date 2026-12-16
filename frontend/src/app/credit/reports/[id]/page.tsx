import type { Metadata } from "next";
import { Suspense } from "react";

import { AccountMatchRow } from "@/components/credit/AccountMatchRow";
import { FlagList } from "@/components/credit/FlagList";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import {
  bureauLabel,
  scaleText,
  scoreText,
  type AccountRow,
  type FlagRow,
  type ReportDetail,
} from "@/lib/credit";
import { creditGet } from "@/lib/creditApi";
import { displayDate } from "@/lib/dates";
import { requestToday } from "@/lib/today";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { CreditReportScreen } from "@/components/wealth/CreditScreens";

export const metadata: Metadata = { title: "Credit report" };

async function View({ id }: { id: string }) {
  const [report, accounts, flags] = await Promise.all([
    creditGet<ReportDetail>(`/reports/${id}`),
    creditGet<{ accounts: AccountRow[]; guarantee_obligations: AccountRow[] }>(`/reports/${id}/accounts`),
    creditGet<{ items: FlagRow[] }>(`/flags?report_id=${id}`),
  ]);
  if (!report || !accounts || !flags) {
    return (
      <Alert tone="danger" title="Couldn't load this report">
        It may not exist, or you may not have access. Try again in a moment.
      </Alert>
    );
  }
  const today = await requestToday();
  if (await newDesignOn()) {
    return (
      <CreditReportScreen
        report={report}
        flags={<FlagList flags={flags.items} />}
        accounts={
          <ul className="space-y-2">
            {accounts.accounts.map((a) => (
              <AccountMatchRow key={a.id} account={a} today={today} />
            ))}
          </ul>
        }
      />
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">
        {bureauLabel(report.bureau)}
        {report.report_date ? `, ${displayDate(report.report_date)}` : ""}
      </h1>
      <p className="text-lg">
        {scoreText(report.score)} {scaleText(report.score)}
      </p>
      {report.synthetic_only ? (
        <Alert tone="info" title="Read with a sample layout">
          This reader has only been checked against sample reports. Compare the figures with your report.
        </Alert>
      ) : null}
      {!report.reading_check.passed ? (
        <Alert tone="warning" title="This report needs a look">
          What was read did not add up to the report&apos;s own totals, so nothing was recorded.
        </Alert>
      ) : null}
      {report.uncovered_kinds.length > 0 ? (
        <Alert tone="info" title="Some accounts cannot be checked yet">
          Truestead holds no records of these kinds yet: {report.uncovered_kinds.join(", ")}.
        </Alert>
      ) : null}
      <section className="space-y-2">
        <h2 className="text-xl font-semibold">What to look at</h2>
        <FlagList flags={flags.items} />
      </section>
      <section className="space-y-2">
        <h2 className="text-xl font-semibold">Accounts on this report</h2>
        <ul className="space-y-2">
          {accounts.accounts.map((a) => (
            <AccountMatchRow key={a.id} account={a} today={today} />
          ))}
        </ul>
      </section>
    </div>
  );
}

export default async function Page({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return (
    <Suspense fallback={<Skeleton label="Loading report" rows={5} />}>
      <View id={id} />
    </Suspense>
  );
}
