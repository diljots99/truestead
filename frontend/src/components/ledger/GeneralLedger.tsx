"use client";

import { Download, SlidersHorizontal } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useId, useState } from "react";

import { Money } from "@/components/Money";
import { Button } from "@/components/ui/Button";
import { Combobox } from "@/components/ui/Combobox";
import { Input } from "@/components/ui/Input";
import { DataTable, type Column } from "@/components/ui/table/DataTable";
import { api } from "@/lib/api/client";
import { displayDate } from "@/lib/dates";
import {
  apiQuery,
  balanceWords,
  csvFileName,
  downloadCsv,
  entryNumber,
  type Filters,
  type GeneralLedgerPage,
  type GeneralLedgerRow,
  kindLabel,
  queryString,
  rangeTotals,
  rangeError,
  toCsv,
} from "@/lib/generalLedger";

const LOAD_FAILED = "We couldn't load more lines. Check your connection, then try again.";
const ALL = "";

export interface AccountOption {
  value: string;
  label: string;
}

/** A line of the table: the opening balance first, then each journal line. */
type TableRow = { kind: "opening" } | { kind: "line"; n: number; row: GeneralLedgerRow };

/**
 * The general ledger: every posted journal line in posting order, with the other side of each
 * entry named. Filters live in the address bar, so the first page arrives from the server; more
 * lines load a page at a time. A running balance is shown when one account is picked.
 */
export function GeneralLedger({
  filters,
  accounts,
  initial,
}: {
  filters: Filters;
  accounts: AccountOption[];
  initial: GeneralLedgerPage;
}) {
  const router = useRouter();
  const filtersId = useId();
  const [open, setOpen] = useState(true);
  const [draft, setDraft] = useState<Filters>(filters);
  const [problem, setProblem] = useState<string>();
  const [rows, setRows] = useState<GeneralLedgerRow[]>(initial.results ?? []);
  const [next, setNext] = useState<string | null>(initial.next ?? null);
  const [busy, setBusy] = useState(false);
  const [moreError, setMoreError] = useState(false);

  const account = initial.account;
  const showBalance = Boolean(account) && rows.some((r) => r.balance);
  const filtered = Boolean(filters.account || filters.q);
  const options = [{ value: ALL, label: "All accounts" }, ...accounts];

  function apply(event: FormEvent) {
    event.preventDefault();
    const error = rangeError(draft);
    setProblem(error);
    if (!error) router.push(`/general-ledger?${queryString({ ...draft, q: draft.q.trim() })}`);
  }

  function clear() {
    setProblem(undefined);
    router.push(`/general-ledger?${queryString({ account: "", from: "", to: "", q: "" })}`);
  }

  async function loadMore() {
    setBusy(true);
    setMoreError(false);
    try {
      const { data } = await api.GET("/general-ledger", {
        params: { query: { ...apiQuery(filters, next!), page_size: 100 } },
      });
      if (!data) throw new Error("no data");
      setRows((previous) => [...previous, ...(data.results ?? [])]);
      setNext(data.next ?? null);
    } catch {
      setMoreError(true);
    }
    setBusy(false);
  }

  const columns: Column<TableRow>[] = [
    {
      key: "n",
      header: "#",
      numeric: true,
      render: (r) => (r.kind === "line" ? r.n : <span aria-hidden="true">—</span>),
    },
    {
      key: "date",
      header: "Posting date",
      sticky: true,
      render: (r) =>
        r.kind === "opening" ? <strong>Opening</strong> : r.row.date ? displayDate(r.row.date) : "No date",
    },
    {
      key: "account",
      header: "Account",
      render: (r) => (r.kind === "line" ? r.row.account_name : (account?.name ?? "")),
    },
    {
      key: "description",
      header: "Description",
      render: (r) => (r.kind === "line" ? r.row.description : ""),
    },
    {
      key: "debit",
      header: "Debit",
      numeric: true,
      render: (r) =>
        r.kind === "line" && r.row.debit ? <Money value={r.row.debit} /> : <span aria-hidden="true">—</span>,
    },
    {
      key: "credit",
      header: "Credit",
      numeric: true,
      render: (r) =>
        r.kind === "line" && r.row.credit ? (
          <Money value={r.row.credit} />
        ) : (
          <span aria-hidden="true">—</span>
        ),
    },
    ...(showBalance
      ? [
          {
            key: "balance",
            header: "Balance",
            numeric: true,
            render: (r: TableRow) => {
              const balance = r.kind === "opening" ? initial.opening_balance : r.row.balance;
              return balance ? (
                <>
                  <Money value={balance as { amount: string; currency: string }} />
                  {balanceWords(balance) ? (
                    <span className="ml-1 text-fg-secondary">{balanceWords(balance)}</span>
                  ) : null}
                </>
              ) : (
                <span aria-hidden="true">—</span>
              );
            },
          } satisfies Column<TableRow>,
        ]
      : []),
    { key: "type", header: "Entry type", render: (r) => (r.kind === "line" ? kindLabel(r.row.kind) : "") },
    {
      key: "entry",
      header: "Entry number",
      render: (r) =>
        r.kind === "line" ? (
          <Link href={`/entries/${r.row.entry_id}`} className="underline">
            {entryNumber(r.row.entry_id)}
            <span className="sr-only">{`, ${r.row.description}`}</span>
          </Link>
        ) : (
          ""
        ),
    },
    {
      key: "against",
      header: "Against account",
      render: (r) => (r.kind === "line" ? (r.row.against ?? []).join(", ") : ""),
    },
  ];

  const tableRows: TableRow[] = [
    ...(initial.opening_balance ? [{ kind: "opening" } as const] : []),
    ...rows.map((row, index) => ({ kind: "line", n: index + 1, row }) as const),
  ];
  const span = columns.length;
  const labelSpan = 4;
  const totals = rangeTotals(initial);
  const footer = (
    <>
      {totals.map((t, index) => (
        <tr key={t.currency} className="border-t-2 border-line-default">
          <th scope="row" colSpan={labelSpan} className="px-3 py-2 text-left">
            {`Totals for the whole range (${t.currency})`}
          </th>
          <td className="tabular px-3 py-2 text-right">
            <Money value={t.debit} />
          </td>
          <td className="tabular px-3 py-2 text-right">
            <Money value={t.credit} />
          </td>
          <td colSpan={span - labelSpan - 2} className="px-3 py-2 text-left">
            {showBalance && index === 0 && initial.closing_balance ? (
              <>
                <span className="text-fg-secondary">Closing balance </span>
                <Money value={initial.closing_balance as { amount: string; currency: string }} />
                {balanceWords(initial.closing_balance) ? (
                  <span className="ml-1 text-fg-secondary">{balanceWords(initial.closing_balance)}</span>
                ) : null}
              </>
            ) : null}
          </td>
        </tr>
      ))}
    </>
  );

  return (
    <div className="space-y-3">
      <div className="flex flex-wrap items-center gap-2">
        <Button
          variant="secondary"
          aria-expanded={open}
          aria-controls={filtersId}
          onClick={() => setOpen((value) => !value)}
        >
          <SlidersHorizontal aria-hidden="true" className="size-4" />
          {open ? "Hide filters" : "Show filters"}
        </Button>
        <Button
          variant="secondary"
          disabled={rows.length === 0}
          onClick={() => downloadCsv(csvFileName(filters), toCsv(initial, rows))}
        >
          <Download aria-hidden="true" className="size-4" />
          Download CSV
        </Button>
        <p className="text-sm text-fg-secondary" aria-live="polite">
          {`Showing ${rows.length} ${rows.length === 1 ? "line" : "lines"}${next ? ", more available" : ""}. The download has the lines shown here.`}
        </p>
      </div>
      {open ? (
        <form
          id={filtersId}
          onSubmit={apply}
          className="flex flex-wrap items-end gap-3"
          aria-label="Filter the general ledger"
        >
          <div className="min-w-64">
            <Combobox
              label="Account"
              options={options}
              value={draft.account}
              onChange={(value) => setDraft({ ...draft, account: value })}
            />
          </div>
          <Input
            label="From"
            type="date"
            value={draft.from}
            onChange={(e) => setDraft({ ...draft, from: e.target.value })}
          />
          <Input
            label="To"
            type="date"
            value={draft.to}
            error={problem}
            onChange={(e) => setDraft({ ...draft, to: e.target.value })}
          />
          <Input
            label="Entry text or number"
            type="search"
            value={draft.q}
            onChange={(e) => setDraft({ ...draft, q: e.target.value })}
          />
          <Button type="submit" variant="secondary">
            Apply filters
          </Button>
          <Button variant="ghost" onClick={clear}>
            Show everything
          </Button>
        </form>
      ) : null}
      {account?.type === "liability" ? (
        <p className="text-sm text-fg-secondary">
          This account is money you owe, so the balance shows what is owed.
        </p>
      ) : null}
      {filters.q && account ? (
        <p className="text-sm text-fg-secondary">
          The balance column is hidden while you search, because a search skips lines the balance counts.
        </p>
      ) : null}
      <DataTable
        caption="General ledger"
        layout="scroll"
        columns={columns}
        rows={tableRows}
        rowKey={(r) => (r.kind === "opening" ? "opening" : `${r.row.entry_id}-${r.row.line_no}`)}
        rowClassName={(r) =>
          r.kind === "line" && r.row.line_no === 1 ? "border-t-2 border-line-default" : undefined
        }
        footer={footer}
        empty={{
          title: filtered ? "No lines match" : "No entries in this range",
          body: filtered
            ? "Try a different account, a wider date range or other words."
            : "Entries appear here once they are posted. Try a wider date range.",
          action: (
            <Button variant="secondary" onClick={clear}>
              Show everything
            </Button>
          ),
        }}
      />
      {moreError ? (
        <p role="alert" className="text-sm text-danger-fg">
          {LOAD_FAILED}
        </p>
      ) : null}
      {next ? (
        <Button variant="secondary" loading={busy} onClick={loadMore}>
          Load more lines
        </Button>
      ) : null}
    </div>
  );
}
