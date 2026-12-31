"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Money } from "@/components/Money";
import { Button } from "@/components/ui/Button";
import { BackLink, PageHeader, ProtoTable, StatGrid, StatusChip } from "@/components/ui/Page";
import { api, csrfToken } from "@/lib/api/client";
import { displayDate } from "@/lib/dates";
import { displayMonth, inr, lines, matchWords, type Payslip, type PayslipYearTotal } from "@/lib/payroll";

const LOAD_FAILED = "We couldn't load more payslips. Check your connection, then try again.";
const link = "text-fg-link underline";

type Uploaded = { ok: boolean; text: string; importId?: string };

/** "Upload a payslip": one file, read and recorded by POST /payroll/payslips (owner only). */
function UploadPayslip({ onRecorded }: { onRecorded: () => Promise<void> }) {
  const input = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<Uploaded | null>(null);

  async function send(file: File) {
    setBusy(true);
    setResult(null);
    const body = new FormData();
    body.append("file", file);
    try {
      const response = await fetch("/api/v1/payroll/payslips", {
        method: "POST",
        body,
        credentials: "same-origin",
        headers: { "X-CSRFToken": csrfToken() },
      });
      const json = (await response.json().catch(() => ({}))) as {
        import_id?: string;
        state?: string;
        deduplicated?: boolean;
        detail?: string;
      };
      if (!response.ok) {
        setResult({ ok: false, text: json.detail ?? "That file was not accepted. Try again." });
      } else if (json.state === "posted") {
        setResult({ ok: true, text: json.deduplicated ? "That payslip was already added." : "Payslip recorded." });
        await onRecorded();
      } else {
        setResult({
          ok: false,
          text: "The file is saved, but the payslip is not recorded yet. It needs checking.",
          importId: json.import_id,
        });
      }
    } catch {
      setResult({ ok: false, text: "The connection dropped. Try again." });
    }
    setBusy(false);
  }

  return (
    <>
      <Button loading={busy} onClick={() => input.current?.click()}>
        Upload a payslip
      </Button>
      <input
        ref={input}
        type="file"
        accept=".pdf,.xlsx,.xls,.csv"
        aria-label="Payslip file"
        className="sr-only"
        tabIndex={-1}
        onChange={(e) => {
          const file = e.target.files?.[0];
          e.target.value = "";
          if (file) void send(file);
        }}
      />
      {result ? (
        <p role={result.ok ? "status" : "alert"} className={`basis-full text-sm ${result.ok ? "" : "text-danger-fg"}`}>
          {result.text}{" "}
          {result.importId ? (
            <Link href={`/imports/${result.importId}`} className={link}>
              Check it
            </Link>
          ) : null}
        </p>
      ) : null}
    </>
  );
}

/** Payslips: the latest months, then year by year. Take-home is what reached the salary account. */
export function PayslipsScreen({
  initial,
  next: initialNext,
  totals,
  year,
}: {
  initial: Payslip[];
  next: string | null;
  totals: PayslipYearTotal[];
  year?: number;
}) {
  const [rows, setRows] = useState(initial);
  const [next, setNext] = useState(initialNext);
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const router = useRouter();

  async function reload() {
    const { data } = await api.GET("/payroll/payslips", {
      params: { query: { year, order: "newest", page_size: 50 } },
    });
    if (data) {
      setRows(data.items ?? []);
      setNext(data.next ?? null);
    }
    // The year totals come from the server page.
    router.refresh();
  }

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

  return (
    <div className="space-y-4">
      <PageHeader title="Payslips" />
      {totals.length > 1 ? (
        <nav aria-label="Show one year" className="flex flex-wrap gap-2">
          {[undefined, ...totals.map((t) => t.year)].map((y) => (
            <Link
              key={y ?? "all"}
              href={y ? `/payroll?year=${y}` : "/payroll"}
              aria-current={year === y ? "page" : undefined}
              className={`rounded-control border border-line-default px-3 py-1 text-sm ${year === y ? "bg-selected font-medium" : ""}`}
            >
              {y ?? "All years"}
            </Link>
          ))}
        </nav>
      ) : null}
      <ProtoTable
        caption="Payslips. Take-home is what reached the salary account."
        columns={[
          { h: "Month" },
          { h: "Gross", num: true },
          { h: "Deductions", num: true },
          { h: "Take-home", num: true },
          { h: "Matched to bank" },
        ]}
        empty={
          year
            ? `No payslips for ${year}.`
            : "No payslips yet. Payslips appear here once a salary slip has been read."
        }
        rows={rows.map((r) => {
          const words = matchWords(r.match_state);
          return [
            <Link key="m" href={`/payroll/${r.id}`} className={link}>
              {displayMonth(r.period ?? "")}
              <span className="sr-only"> payslip from {r.employer}</span>
            </Link>,
            <Money key="g" value={inr(r.gross)} />,
            <Money key="d" value={inr(r.total_deductions)} />,
            <Money key="n" value={inr(r.net)} />,
            r.matched_entry_id ? (
              <Link key="c" href={`/entries/${r.matched_entry_id}`} className={link}>
                Salary credit found
                {r.matched_entry_date ? <span className="sr-only"> on {displayDate(r.matched_entry_date)}</span> : null}
              </Link>
            ) : (
              <StatusChip key="c" tone={words.tone}>
                {words.label}
              </StatusChip>
            ),
          ];
        })}
      />
      {failed ? (
        <p role="alert" className="text-sm text-danger-fg">
          {LOAD_FAILED}
        </p>
      ) : null}
      <div className="flex flex-wrap items-center gap-3">
        {next ? (
          <Button variant="secondary" loading={busy} onClick={loadMore}>
            Load more payslips
          </Button>
        ) : null}
        <UploadPayslip onRecorded={reload} />
        {rows[0] ? (
          <Link href={`/payroll/${rows[0].id}`} className={`text-sm ${link}`}>
            Open the {displayMonth(rows[0].period ?? "")} payslip
          </Link>
        ) : null}
      </div>
      {totals.length > 0 ? (
        <ProtoTable
          caption="Year by year"
          columns={[
            { h: "Year" },
            { h: "Payslips", num: true },
            { h: "Gross pay", num: true },
            { h: "Deductions", num: true },
            { h: "Net pay", num: true },
            { h: "Matched to a bank credit", num: true },
          ]}
          rows={totals.map((t) => [
            t.year,
            t.slips,
            <Money key="g" value={inr(t.gross)} />,
            <Money key="d" value={inr(t.total_deductions)} />,
            <Money key="n" value={inr(t.net)} />,
            `${t.matched} of ${t.slips}`,
          ])}
        />
      ) : null}
    </div>
  );
}

/** One payslip: earnings and deductions in one table. */
export function PayslipScreen({ slip }: { slip: Payslip }) {
  const words = matchWords(slip.match_state);
  const items = [
    ...lines(slip.earnings).map((l) => ({ ...l, kind: "Earning" })),
    ...lines(slip.deductions).map((l) => ({ ...l, kind: "Deduction" })),
  ];
  return (
    <div className="space-y-4">
      <BackLink href="/payroll">← All payslips</BackLink>
      <PageHeader title={`${displayMonth(slip.period ?? "")} payslip`} description={slip.employer} />
      <StatGrid
        items={[
          { title: "Gross pay", value: <Money value={inr(slip.gross)} /> },
          { title: "Total deductions", value: <Money value={inr(slip.total_deductions)} /> },
          { title: "Net pay", value: <Money value={inr(slip.net)} />, note: words.label },
        ]}
      />
      <p className="max-w-reading text-sm text-fg-secondary">
        {words.meaning}{" "}
        {slip.matched_entry_id ? (
          <Link href={`/entries/${slip.matched_entry_id}`} className={link}>
            {slip.matched_entry_date ? `Credited ${displayDate(slip.matched_entry_date)}` : "See the credit"}
          </Link>
        ) : null}
      </p>
      <ProtoTable
        caption="Earnings and deductions"
        columns={[{ h: "Item" }, { h: "Kind" }, { h: "Amount", num: true }]}
        empty="This payslip has no lines."
        rows={items.map((i) => [i.label, i.kind, <Money key="a" value={inr(i.amount)} />])}
      />
    </div>
  );
}
