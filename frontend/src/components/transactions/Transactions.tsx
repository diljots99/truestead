"use client";

import Decimal from "decimal.js";
import { SlidersHorizontal } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type FormEvent, useId, useState } from "react";

import { Money } from "@/components/Money";
import { Badge } from "@/components/ui/Display";
import { Button } from "@/components/ui/Button";
import { DatePresetSelect } from "@/components/ui/DatePresetSelect";
import { Combobox } from "@/components/ui/Combobox";
import { Input } from "@/components/ui/Input";
import { type Column, DataTable, type SortDirection } from "@/components/ui/table/DataTable";
import { api } from "@/lib/api/client";
import { displayDate } from "@/lib/dates";
import {
  apiQuery,
  DIRECTION_WORDS,
  type Filters,
  filterProblem,
  isFiltered,
  pagePath,
  toTransactionRow,
  type TransactionRow,
  type View,
} from "@/lib/transactions";
import type { components } from "@/lib/api/schema";

type Entry = components["schemas"]["Entry"];

const LOAD_FAILED = "We couldn't load more transactions. Check your connection, then try again.";

export interface Option {
  value: string;
  label: string;
}

const VIEWS: { view: View; label: string }[] = [
  { view: "all", label: "All" },
  { view: "categorised", label: "Categorised" },
  { view: "uncategorised", label: "Uncategorised" },
  { view: "transfer", label: "Transfers" },
];

/**
 * Every transaction across every account, newest first, fifty at a time. The filters, the view and
 * the sort order live in the address bar, so the first page comes from the server and a link keeps
 * them. Searching, sorting and paging are all done by the server.
 */
export function Transactions({
  filters,
  accounts,
  categories,
  initial,
  next: initialNext,
  presetsToday,
}: {
  filters: Filters;
  accounts: Option[];
  categories: Option[];
  initial: Entry[];
  next: string | null;
  /** New design: show the shared date presets, given the household's today. */
  presetsToday?: string;
}) {
  const router = useRouter();
  const filtersId = useId();
  const [open, setOpen] = useState(isFiltered({ ...filters, view: "all" }));
  const [draft, setDraft] = useState(filters);
  const [problem, setProblem] = useState<ReturnType<typeof filterProblem>>();
  const [rows, setRows] = useState<TransactionRow[]>(initial.map(toTransactionRow));
  const [next, setNext] = useState(initialNext);
  const [busy, setBusy] = useState(false);
  const [moreError, setMoreError] = useState(false);

  function apply(event: FormEvent) {
    event.preventDefault();
    const found = filterProblem(draft);
    setProblem(found);
    if (!found) router.push(pagePath({ ...draft, q: draft.q.trim() }));
  }

  async function loadMore() {
    setBusy(true);
    setMoreError(false);
    try {
      const { data } = await api.GET("/entries", { params: { query: apiQuery(filters, next!) } });
      if (!data) throw new Error("no data");
      setRows((previous) => [...previous, ...(data.results ?? []).map(toTransactionRow)]);
      setNext(data.next ?? null);
    } catch {
      setMoreError(true);
    }
    setBusy(false);
  }

  const sortKey = filters.order === "largest" || filters.order === "smallest" ? "amount" : "date";
  const direction: SortDirection =
    filters.order === "oldest" || filters.order === "smallest" ? "ascending" : "descending";

  function sortBy(key: string, to: SortDirection) {
    const order =
      key === "amount"
        ? to === "ascending"
          ? "smallest"
          : "largest"
        : to === "ascending"
          ? "oldest"
          : "newest";
    router.push(pagePath({ ...filters, order }));
  }

  const newDesign = presetsToday !== undefined;
  const totals = rows.reduce(
    (t, r) => {
      const a = new Decimal(r.amount.amount).abs();
      return r.direction === "in" ? { ...t, in: t.in.plus(a) } : r.direction === "out" ? { ...t, out: t.out.plus(a) } : t;
    },
    { in: new Decimal(0), out: new Decimal(0) },
  );

  const columns: Column<TransactionRow>[] = [
    {
      key: "date",
      header: "Date",
      sortable: true,
      render: (r) => (r.date ? displayDate(r.date) : "No date"),
    },
    {
      key: "description",
      header: "Description",
      render: (r) => (
        <span className="inline-flex flex-wrap items-center gap-2">
          <Link href={`/entries/${r.id}`} className="underline">
            {r.description}
          </Link>
          {r.draft ? <Badge>Draft</Badge> : null}
        </span>
      ),
    },
    { key: "accounts", header: "Account", render: (r) => r.accounts },
    { key: "category", header: "Category", render: (r) => r.category },
    {
      key: "amount",
      header: "Amount",
      numeric: true,
      sortable: true,
      render: (r) => (
        <Money value={r.amount} flow={r.direction === "in" ? "in" : r.direction === "out" ? "out" : "none"} />
      ),
    },
    { key: "direction", header: "Direction", render: (r) => DIRECTION_WORDS[r.direction] },
  ];

  return (
    <div className="space-y-3">
      <nav aria-label="Which transactions" className="flex flex-wrap items-center gap-2">
        {VIEWS.map(({ view, label }) => (
          <Link
            key={view}
            href={pagePath({ ...filters, view })}
            aria-current={filters.view === view ? "page" : undefined}
            className={`rounded-control border border-line-default px-3 py-1 text-sm ${filters.view === view ? "bg-selected font-medium" : ""}`}
          >
            {newDesign && view === "uncategorised" ? "Needs a category" : label}
          </Link>
        ))}
        <Link href="/reports/categories" className="ml-2 text-sm underline">
          See totals by category
        </Link>
      </nav>
      <Button
        variant="secondary"
        aria-expanded={open}
        aria-controls={filtersId}
        onClick={() => setOpen((v) => !v)}
      >
        <SlidersHorizontal aria-hidden="true" className="size-4" />
        {open ? "Hide filters" : newDesign ? "Search and filter" : "Show filters"}
      </Button>
      {open ? (
        <form
          id={filtersId}
          onSubmit={apply}
          className="flex flex-wrap items-end gap-3"
          aria-label="Filter transactions"
        >
          <div className="min-w-56">
            <Combobox
              label="Account"
              options={[{ value: "", label: "All accounts" }, ...accounts]}
              value={draft.account}
              onChange={(value) => setDraft({ ...draft, account: value })}
            />
          </div>
          <div className="min-w-56">
            <Combobox
              label="Category"
              options={[{ value: "", label: "All categories" }, ...categories]}
              value={draft.category}
              onChange={(value) => setDraft({ ...draft, category: value })}
            />
          </div>
          {presetsToday ? (
            <DatePresetSelect today={presetsToday} onPick={(range) => setDraft({ ...draft, from: range.from, to: range.to })} />
          ) : null}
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
            error={problem?.field === "to" ? problem.message : undefined}
            onChange={(e) => setDraft({ ...draft, to: e.target.value })}
          />
          <Input
            label="Lowest amount"
            inputMode="decimal"
            value={draft.min}
            error={problem?.field === "min" || problem?.field === "range" ? problem.message : undefined}
            onChange={(e) => setDraft({ ...draft, min: e.target.value })}
          />
          <Input
            label="Highest amount"
            inputMode="decimal"
            value={draft.max}
            error={problem?.field === "max" ? problem.message : undefined}
            onChange={(e) => setDraft({ ...draft, max: e.target.value })}
          />
          <Input
            label="Search descriptions"
            type="search"
            value={draft.q}
            onChange={(e) => setDraft({ ...draft, q: e.target.value })}
          />
          <Button type="submit" variant="secondary">
            Apply filters
          </Button>
          <Button
            variant="ghost"
            onClick={() =>
              router.push(
                pagePath({
                  ...filters,
                  account: "",
                  category: "",
                  from: "",
                  to: "",
                  q: "",
                  min: "",
                  max: "",
                }),
              )
            }
          >
            Clear filters
          </Button>
        </form>
      ) : null}
      <p className="text-sm text-fg-secondary" aria-live="polite">
        {`${newDesign ? "" : "Showing "}${rows.length} ${rows.length === 1 ? "transaction" : "transactions"}${next ? ", more available" : ""}`}
        {newDesign ? (
          <>
            {" · in "}
            <Money value={{ amount: totals.in.toFixed(2), currency: "INR" }} />
            {" · out "}
            <Money value={{ amount: totals.out.toFixed(2), currency: "INR" }} />
          </>
        ) : (
          "."
        )}
      </p>
      <DataTable
        caption="Transactions across all accounts"
        columns={columns}
        rows={rows}
        rowKey={(r) => r.id}
        sort={{ key: sortKey, direction }}
        onSortChange={sortBy}
        empty={
          isFiltered(filters)
            ? {
                title: "No transactions match",
                body: "Try a wider date range, a different account or other words.",
                action: (
                  <Button variant="secondary" onClick={() => router.push("/transactions")}>
                    Clear filters
                  </Button>
                ),
              }
            : {
                title: "No transactions yet",
                body: "Transactions appear here once you record or import them.",
              }
        }
      />
      {moreError ? (
        <p role="alert" className="text-sm text-danger-fg">
          {LOAD_FAILED}
        </p>
      ) : null}
      {next ? (
        <Button variant="secondary" loading={busy} onClick={loadMore}>
          Load more transactions
        </Button>
      ) : null}
    </div>
  );
}
