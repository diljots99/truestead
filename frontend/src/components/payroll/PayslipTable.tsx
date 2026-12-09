"use client";

import Link from "next/link";
import { useState } from "react";

import { Money } from "@/components/Money";
import { Badge } from "@/components/ui/Display";
import { Button } from "@/components/ui/Button";
import { DataTable, type Column } from "@/components/ui/table/DataTable";
import { api } from "@/lib/api/client";
import { displayDate } from "@/lib/dates";
import { displayMonth, inr, matchWords, type Payslip } from "@/lib/payroll";

const LOAD_FAILED = "We couldn't load more payslips. Check your connection, then try again.";

/** Payslips newest first, a page at a time. A slip with no bank credit is shown as not matched. */
export function PayslipTable({
  initial,
  next: initialNext,
  year,
}: {
  initial: Payslip[];
  next: string | null;
  year?: number;
}) {
  const [rows, setRows] = useState(initial);
  const [next, setNext] = useState(initialNext);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);

  async function loadMore() {
    setBusy(true);
    setFailed(false);
    try {
      const { data } = await api.GET("/payroll/payslips", {
        params: { query: { year, order: "newest", cursor: next!, page_size: 50 } },
      });
      if (!data) throw new Error("no data");
      setRows((previous) => [...previous, ...(data.items ?? [])]);
      setNext(data.next ?? null);
    } catch {
      setFailed(true);
    }
    setBusy(false);
  }

  const columns: Column<Payslip>[] = [
    { key: "month", header: "Month", render: (r) => displayMonth(r.period ?? "") },
    { key: "employer", header: "Employer", render: (r) => r.employer },
    { key: "gross", header: "Gross pay", numeric: true, render: (r) => <Money value={inr(r.gross)} /> },
    {
      key: "deductions",
      header: "Deductions",
      numeric: true,
      render: (r) => <Money value={inr(r.total_deductions)} />,
    },
    { key: "net", header: "Net pay", numeric: true, render: (r) => <Money value={inr(r.net)} /> },
    {
      key: "credit",
      header: "Bank credit",
      render: (r) => {
        const words = matchWords(r.match_state);
        return (
          <span className="inline-flex flex-wrap items-center gap-2">
            <Badge tone={words.tone}>{words.label}</Badge>
            {r.matched_entry_id ? (
              <Link href={`/entries/${r.matched_entry_id}`} className="underline">
                {r.matched_entry_date ? `Credited ${displayDate(r.matched_entry_date)}` : "See the credit"}
              </Link>
            ) : null}
          </span>
        );
      },
    },
    {
      key: "details",
      header: "Details",
      render: (r) => (
        <Link href={`/payroll/${r.id}`} className="underline">
          {`See ${displayMonth(r.period ?? "")} payslip`}
        </Link>
      ),
    },
  ];

  return (
    <div className="space-y-3">
      <DataTable
        caption="Payslips, newest first"
        columns={columns}
        rows={rows}
        rowKey={(r) => r.id!}
        empty={{
          title: year ? `No payslips for ${year}` : "No payslips yet",
          body: "Payslips appear here once a salary slip has been read. Ask the household owner to add one.",
        }}
      />
      {failed ? (
        <p role="alert" className="text-sm text-danger-fg">
          {LOAD_FAILED}
        </p>
      ) : null}
      {next ? (
        <Button variant="secondary" loading={busy} onClick={loadMore}>
          Load more payslips
        </Button>
      ) : null}
    </div>
  );
}
