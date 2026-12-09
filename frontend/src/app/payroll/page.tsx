import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { Money } from "@/components/Money";
import { PayslipTable } from "@/components/payroll/PayslipTable";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverApi } from "@/lib/bff";
import { inr } from "@/lib/payroll";

export const metadata: Metadata = { title: "Payroll" };

async function Payslips({ searchParams }: { searchParams: Promise<{ year?: string }> }) {
  const { year: raw } = await searchParams;
  const year = raw && /^\d{4}$/.test(raw) ? Number(raw) : undefined;
  const api = await serverApi();
  const { data } = await api.GET("/payroll/payslips", {
    params: { query: { year, order: "newest", page_size: 50 } },
  });
  if (!data) {
    return (
      <Alert tone="danger" title="Couldn't load your payslips">
        Try again in a moment.
      </Alert>
    );
  }
  const totals = data.year_totals ?? [];
  const link = "rounded-control border border-line-default px-3 py-1 text-sm";
  return (
    <div className="space-y-6">
      {totals.length > 0 ? (
        <section aria-labelledby="yearly" className="space-y-2">
          <h2 id="yearly" className="font-serif text-xl font-semibold">
            Year by year
          </h2>
          <table className="w-full max-w-content text-sm">
            <caption className="sr-only">Salary totals for each calendar year</caption>
            <thead className="bg-surface-sunken text-left text-fg-secondary">
              <tr>
                <th scope="col" className="p-2 font-medium">
                  Year
                </th>
                <th scope="col" className="p-2 text-right font-medium">
                  Payslips
                </th>
                <th scope="col" className="p-2 text-right font-medium">
                  Gross pay
                </th>
                <th scope="col" className="p-2 text-right font-medium">
                  Deductions
                </th>
                <th scope="col" className="p-2 text-right font-medium">
                  Net pay
                </th>
                <th scope="col" className="p-2 text-right font-medium">
                  Matched to a bank credit
                </th>
              </tr>
            </thead>
            <tbody>
              {totals.map((t) => (
                <tr key={t.year} className="border-t border-line-subtle">
                  <th scope="row" className="p-2 text-left font-medium">
                    {t.year}
                  </th>
                  <td className="tabular p-2 text-right">{t.slips}</td>
                  <td className="p-2 text-right">
                    <Money value={inr(t.gross)} />
                  </td>
                  <td className="p-2 text-right">
                    <Money value={inr(t.total_deductions)} />
                  </td>
                  <td className="p-2 text-right">
                    <Money value={inr(t.net)} />
                  </td>
                  <td className="tabular p-2 text-right">{`${t.matched} of ${t.slips}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      ) : null}
      {totals.length > 1 ? (
        <nav aria-label="Show one year" className="flex flex-wrap gap-2">
          <Link
            href="/payroll"
            aria-current={year ? undefined : "page"}
            className={`${link} ${year ? "" : "bg-selected font-medium"}`}
          >
            All years
          </Link>
          {totals.map((t) => (
            <Link
              key={t.year}
              href={`/payroll?year=${t.year}`}
              aria-current={year === t.year ? "page" : undefined}
              className={`${link} ${year === t.year ? "bg-selected font-medium" : ""}`}
            >
              {t.year}
            </Link>
          ))}
        </nav>
      ) : null}
      <PayslipTable key={year ?? "all"} initial={data.items ?? []} next={data.next ?? null} year={year} />
    </div>
  );
}

export default function PayrollPage({ searchParams }: { searchParams: Promise<{ year?: string }> }) {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Payroll</h1>
      <p className="max-w-reading text-fg-secondary">
        Your salary slips, month by month: what you earned, what was taken off and what you were paid. Each
        net pay is matched to the credit in your bank account when there is one. A slip that is not matched is
        normal when that bank statement is not loaded yet.
      </p>
      <Suspense fallback={<Skeleton label="Loading your payslips" rows={5} />}>
        <Payslips searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
