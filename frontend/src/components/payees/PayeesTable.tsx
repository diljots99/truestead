"use client";

import { useCallback, useEffect, useState } from "react";

import { PayeeDetail } from "@/components/payees/PayeeDetail";
import { Badge } from "@/components/ui/Display";
import { Button } from "@/components/ui/Button";
import { FIELD } from "@/components/ui/field";
import { DataTable, type Column, type SortDirection } from "@/components/ui/table/DataTable";
import { displayDate } from "@/lib/dates";
import { f05 } from "@/lib/f05";
import {
  type PayeePage,
  type PayeeRow,
  PAGE_SIZE,
  ROLE_SUGGESTIONS,
  balanceWords,
  fromOrdering,
  listQuery,
  parseRoles,
  toOrdering,
} from "@/lib/payees";

const LOAD_FAILED = "We couldn't load your people. Check your connection, then try again.";

/** Inline edit of one text value: shows it with an Edit button, or an input with Save and Cancel. */
function InlineEdit({
  label,
  value,
  display,
  canEdit,
  onSave,
  suggestions,
}: {
  label: string;
  value: string;
  display: React.ReactNode;
  canEdit: boolean;
  onSave: (next: string) => Promise<string | null>;
  suggestions?: string[];
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(value);
  const [error, setError] = useState<string | null>(null);
  const listId = `${label}-${value}`.replace(/\s+/g, "-");
  if (!editing) {
    return (
      <span className="flex flex-wrap items-center gap-2">
        {display}
        {canEdit ? (
          <Button
            variant="ghost"
            size="compact"
            aria-label={`Edit ${label.toLowerCase()} for ${value || "this person"}`}
            onClick={() => {
              setDraft(value);
              setEditing(true);
            }}
          >
            Edit
          </Button>
        ) : null}
      </span>
    );
  }
  return (
    <form
      className="flex flex-wrap items-center gap-2"
      onSubmit={async (e) => {
        e.preventDefault();
        const problem = await onSave(draft);
        if (problem) return setError(problem);
        setError(null);
        setEditing(false);
      }}
    >
      <label className="sr-only" htmlFor={listId}>
        {label}
      </label>
      <input
        id={listId}
        className={FIELD}
        value={draft}
        list={suggestions ? `${listId}-options` : undefined}
        onChange={(e) => setDraft(e.target.value)}
      />
      {suggestions ? (
        <datalist id={`${listId}-options`}>
          {suggestions.map((s) => (
            <option key={s} value={s} />
          ))}
        </datalist>
      ) : null}
      <Button type="submit" size="compact">
        Save
      </Button>
      <Button size="compact" variant="secondary" onClick={() => setEditing(false)}>
        Cancel
      </Button>
      {error ? (
        <span role="alert" className="text-sm text-danger-fg">
          {error}
        </span>
      ) : null}
    </form>
  );
}

/**
 * The people and businesses you pay or are paid by: search, sort, filter by role, rename and tag
 * them in place, open one to see their payments and what is owed. Paged by the server.
 */
export function PayeesTable({ canEdit }: { canEdit: boolean }) {
  const [page, setPage] = useState(1);
  const [searchDraft, setSearchDraft] = useState("");
  const [search, setSearch] = useState("");
  const [role, setRole] = useState("");
  const [ordering, setOrdering] = useState("-entries");
  const [data, setData] = useState<PayeePage | null>(null);
  const [error, setError] = useState<string>();
  const [openId, setOpenId] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const [seedNote, setSeedNote] = useState("");

  useEffect(() => {
    let current = true;
    f05<PayeePage>("GET", listQuery({ page, search, role, ordering }), undefined, LOAD_FAILED).then((r) => {
      if (!current) return;
      if (r.ok) {
        setData(r.data);
        setError(undefined);
      } else setError(r.message);
    });
    return () => {
      current = false;
    };
  }, [page, search, role, ordering, attempt]);

  const reload = useCallback(() => setAttempt((n) => n + 1), []);

  async function save(row: PayeeRow, body: Record<string, unknown>): Promise<string | null> {
    const result = await f05("PATCH", `/payees/${row.id}`, body);
    if (!result.ok) return result.message;
    reload();
    return null;
  }

  async function seed() {
    setSeedNote("Reading your payments…");
    let remaining = 1;
    let made = 0;
    let last = Number.POSITIVE_INFINITY;
    while (remaining > 0) {
      const r = await f05<{ people_created: number; remaining: number; read: number }>(
        "POST",
        "/payees/seed",
        { limit: 500 },
      );
      if (!r.ok) return setSeedNote(r.message);
      made += r.data.people_created;
      remaining = r.data.read === 0 ? 0 : r.data.remaining;
      // Entries the reader cannot read never get a person, so stop when a pass makes no headway.
      if (r.data.people_created === 0 && remaining >= last) break;
      last = remaining;
    }
    setSeedNote(made === 0 ? "Everyone is already in the list." : `Added ${made} people from your payments.`);
    reload();
  }

  const columns: Column<PayeeRow>[] = [
    {
      key: "name",
      header: "Name",
      sortable: true,
      sticky: true,
      render: (row) => (
        <InlineEdit
          label="Name"
          value={row.name}
          display={
            <button type="button" className="text-left font-medium text-fg-link underline" onClick={() => setOpenId(row.id)}>
              {row.name}
            </button>
          }
          canEdit={canEdit}
          onSave={(next) => save(row, { name: next })}
        />
      ),
    },
    {
      key: "roles",
      header: "Roles",
      render: (row) => (
        <InlineEdit
          label="Roles"
          value={row.roles.join(", ")}
          display={
            row.roles.length ? (
              <span className="flex flex-wrap gap-1">
                {row.roles.map((r) => (
                  <Badge key={r}>{r}</Badge>
                ))}
              </span>
            ) : (
              <span className="text-fg-secondary">No role yet</span>
            )
          }
          canEdit={canEdit}
          suggestions={ROLE_SUGGESTIONS}
          onSave={(next) => save(row, { roles: parseRoles(next) })}
        />
      ),
    },
    {
      key: "upi",
      header: "UPI ids",
      render: (row) =>
        row.upi_ids.length === 0 ? (
          <span className="text-fg-secondary">None</span>
        ) : (
          <span>
            {row.upi_ids[0].value}
            {row.upi_ids.length > 1 ? ` and ${row.upi_ids.length - 1} more` : ""}
          </span>
        ),
    },
    { key: "entries", header: "Payments", numeric: true, sortable: true, render: (row) => row.entry_count ?? 0 },
    {
      key: "last_seen",
      header: "Last seen",
      sortable: true,
      render: (row) => (row.last_seen ? displayDate(row.last_seen) : <span className="text-fg-secondary">Never</span>),
    },
    {
      key: "balance",
      header: "Owed",
      render: (row) =>
        row.balance ? balanceWords(row.balance) : <span className="text-fg-secondary">Nothing recorded</span>,
    },
  ];

  const open = data?.results.find((p) => p.id === openId) ?? null;
  const lastPage = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1;
  const sort = fromOrdering(ordering);

  return (
    <div className="space-y-4">
      <form
        className="flex flex-wrap items-end gap-3"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setSearch(searchDraft);
        }}
      >
        <div className="grid gap-1">
          <label htmlFor="people-search" className="text-sm font-medium">
            Search by name or UPI id
          </label>
          <input id="people-search" className={FIELD} value={searchDraft} onChange={(e) => setSearchDraft(e.target.value)} />
        </div>
        <div className="grid gap-1">
          <label htmlFor="people-role" className="text-sm font-medium">
            Role
          </label>
          <select
            id="people-role"
            className={FIELD}
            value={role}
            onChange={(e) => {
              setPage(1);
              setRole(e.target.value);
            }}
          >
            <option value="">Any role</option>
            {ROLE_SUGGESTIONS.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </select>
        </div>
        <Button type="submit">Search</Button>
        {canEdit ? (
          <Button variant="secondary" onClick={() => void seed()}>
            Add people from my payments
          </Button>
        ) : null}
      </form>
      <p role="status" className="text-sm text-fg-secondary">
        {seedNote}
      </p>
      <DataTable
        caption="People and payees: everyone you pay or are paid by"
        columns={columns}
        rows={data?.results ?? []}
        rowKey={(row) => row.id}
        loading={!data && !error}
        error={error}
        onRetry={reload}
        sort={sort}
        onSortChange={(key: string, direction: SortDirection) => {
          setPage(1);
          setOrdering(toOrdering(key, direction));
        }}
        empty={{
          title: "No people or payees yet",
          body: canEdit
            ? "Use “Add people from my payments” to list everyone you pay by UPI."
            : "Ask the household owner to add people from your payments.",
        }}
        pagination={{
          hasPrevious: page > 1,
          hasNext: page < lastPage,
          onPrevious: () => setPage(page - 1),
          onNext: () => setPage(page + 1),
        }}
      />
      {data ? (
        <p className="text-sm text-fg-secondary">{`${data.count} ${data.count === 1 ? "person" : "people"}`}</p>
      ) : null}
      {open ? (
        <PayeeDetail person={open} canEdit={canEdit} onChanged={reload} onClose={() => setOpenId(null)} />
      ) : null}
    </div>
  );
}
