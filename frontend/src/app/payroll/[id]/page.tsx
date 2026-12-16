import type { Metadata } from "next";
import Link from "next/link";
import { Suspense, type ReactNode } from "react";

import { Money } from "@/components/Money";
import { PayslipScreen } from "@/components/payroll/PayslipScreens";
import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Display";
import { Breadcrumbs } from "@/components/ui/Layout";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { displayDate } from "@/lib/dates";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { displayMonth, inr, lines, matchWords } from "@/lib/payroll";

export const metadata: Metadata = { title: "Payslip" };

function LineTable({
  caption,
  rows,
  total,
  totalLabel,
}: {
  caption: string;
  rows: { label: string; amount: string }[];
  total?: string;
  totalLabel: string;
}) {
  return (
    <table className="w-full text-sm">
      <caption className="pb-2 text-left font-serif text-xl font-semibold">{caption}</caption>
      <thead className="sr-only">
        <tr>
          <th scope="col">Item</th>
          <th scope="col">Amount</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r) => (
          <tr key={r.label} className="border-t border-line-subtle">
            <th scope="row" className="p-2 text-left font-normal">
              {r.label}
            </th>
            <td className="p-2 text-right">
              <Money value={inr(r.amount)} />
            </td>
          </tr>
        ))}
      </tbody>
      <tfoot>
        <tr className="border-t-2 border-line-default font-medium">
          <th scope="row" className="p-2 text-left">
            {totalLabel}
          </th>
          <td className="p-2 text-right">
            <Money value={inr(total)} />
          </td>
        </tr>
      </tfoot>
    </table>
  );
}

async function Detail({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const api = await serverApi();
  const { data, response } = await api.GET("/payroll/payslips/{payslipId}", {
    params: { path: { payslipId: id } },
  });
  if (!data) {
    return (
      <Alert
        tone={response.status === 404 ? "warning" : "danger"}
        title={response.status === 404 ? "We couldn't find that payslip" : "Couldn't load this payslip"}
      >
        <Link href="/payroll" className="underline">
          Back to all payslips
        </Link>
      </Alert>
    );
  }
  if (await newDesignOn()) return <PayslipScreen slip={data} />;
  const month = displayMonth(data.period ?? "");
  const words = matchWords(data.match_state);
  return (
    <div className="space-y-6">
      <div className="space-y-1">
        <h1 className="font-serif text-3xl font-semibold">{`${month} payslip`}</h1>
        <p className="text-fg-secondary">{data.employer}</p>
      </div>
      <div className="flex flex-wrap items-center gap-3">
        <span className="text-fg-secondary">Net pay</span>
        <span className="text-xl font-semibold">
          <Money value={inr(data.net)} />
        </span>
        <Badge tone={words.tone}>{words.label}</Badge>
        {data.matched_entry_id ? (
          <Link href={`/entries/${data.matched_entry_id}`} className="underline">
            {data.matched_entry_date ? `Credited ${displayDate(data.matched_entry_date)}` : "See the credit"}
          </Link>
        ) : null}
      </div>
      <p className="max-w-reading text-sm text-fg-secondary">{words.meaning}</p>
      <div className="grid max-w-content gap-8 md:grid-cols-2">
        <LineTable caption="Earnings" rows={lines(data.earnings)} total={data.gross} totalLabel="Gross pay" />
        <LineTable
          caption="Deductions"
          rows={lines(data.deductions)}
          total={data.total_deductions}
          totalLabel="Total deductions"
        />
      </div>
    </div>
  );
}

function OldFrame({ children }: { children: ReactNode }) {
  return (
    <div className="space-y-4">
      <Breadcrumbs items={[{ label: "Payroll", href: "/payroll" }, { label: "Payslip" }]} />
      {children}
    </div>
  );
}

async function Body({ params }: { params: Promise<{ id: string }> }) {
  if (await newDesignOn()) return <Detail params={params} />;
  return (
    <OldFrame>
      <Detail params={params} />
    </OldFrame>
  );
}

export default function PayslipPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense
      fallback={
        <OldFrame>
          <Skeleton label="Loading the payslip" rows={5} />
        </OldFrame>
      }
    >
      <Body params={params} />
    </Suspense>
  );
}
