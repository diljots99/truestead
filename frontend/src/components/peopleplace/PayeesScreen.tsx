"use client";

import { useCallback, useEffect, useState } from "react";

import { PayeeDetail } from "@/components/payees/PayeeDetail";
import { Alert } from "@/components/ui/Alert";
import { EmptyState } from "@/components/ui/EmptyState";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import { f05 } from "@/lib/f05";
import { type PayeePage, type PayeeRow, PAGE_SIZE, balanceWords, listQuery } from "@/lib/payees";

const LOAD_FAILED = "We couldn't load your people. Check your connection, then try again.";

/** Loads one page of payees for both people screens (the same list, two layouts). */
function usePayees(search: string, page: number) {
  const [data, setData] = useState<PayeePage | null>(null);
  const [error, setError] = useState<string>();
  const [attempt, setAttempt] = useState(0);
  useEffect(() => {
    let current = true;
    f05<PayeePage>("GET", listQuery({ page, search, role: "", ordering: "-entries" }), undefined, LOAD_FAILED).then((r) => {
      if (!current) return;
      if (r.ok) {
        setData(r.data);
        setError(undefined);
      } else setError(r.message);
    });
    return () => {
      current = false;
    };
  }, [page, search, attempt]);
  return { data, error, reload: useCallback(() => setAttempt((n) => n + 1), []) };
}

function Pager({ page, data, setPage }: { page: number; data: PayeePage | null; setPage: (n: number) => void }) {
  const last = data ? Math.max(1, Math.ceil(data.count / PAGE_SIZE)) : 1;
  if (last <= 1) return null;
  return (
    <div className="flex items-center gap-2">
      <button type="button" className={BUTTON_SECONDARY} disabled={page <= 1} onClick={() => setPage(page - 1)}>
        Previous
      </button>
      <span className="text-sm text-fg-secondary">
        Page {page} of {last}
      </span>
      <button type="button" className={BUTTON_SECONDARY} disabled={page >= last} onClick={() => setPage(page + 1)}>
        Next
      </button>
    </div>
  );
}

/** The prototype's Payees: Name, They are, UPI ids, Action (Add UPI id), with a search. */
export function PayeesScreen({ canEdit }: { canEdit: boolean }) {
  const [page, setPage] = useState(1);
  const [draft, setDraft] = useState("");
  const [search, setSearch] = useState("");
  const [openId, setOpenId] = useState<string | null>(null);
  const [seedNote, setSeedNote] = useState("");
  const { data, error, reload } = usePayees(search, page);
  const open = data?.results.find((p) => p.id === openId) ?? null;

  async function seed() {
    setSeedNote("Reading your payments…");
    let remaining = 1;
    let made = 0;
    let last = Number.POSITIVE_INFINITY;
    while (remaining > 0) {
      const r = await f05<{ people_created: number; remaining: number; read: number }>("POST", "/payees/seed", { limit: 500 });
      if (!r.ok) return setSeedNote(r.message);
      made += r.data.people_created;
      remaining = r.data.read === 0 ? 0 : r.data.remaining;
      if (r.data.people_created === 0 && remaining >= last) break;
      last = remaining;
    }
    setSeedNote(made === 0 ? "Everyone is already in the list." : `Added ${made} people from your payments.`);
    reload();
  }

  return (
    <div className="space-y-4">
      <form
        role="search"
        className="flex flex-wrap items-end gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setPage(1);
          setSearch(draft);
        }}
      >
        <div className="space-y-1">
          <label htmlFor="payee-search" className="block text-sm font-medium">
            Search by name or UPI id
          </label>
          <input id="payee-search" type="search" className={FIELD} value={draft} onChange={(e) => setDraft(e.target.value)} />
        </div>
        <button type="submit" className={BUTTON_PRIMARY}>
          Search
        </button>
        {canEdit ? (
          <button type="button" className={BUTTON_SECONDARY} onClick={() => void seed()}>
            Add people from my payments
          </button>
        ) : null}
      </form>
      <p role="status" className="text-sm text-fg-secondary">
        {seedNote}
      </p>
      {error ? (
        <Alert tone="danger" title="Couldn't load your people">
          {error}{" "}
          <button type="button" className="underline" onClick={reload}>
            Try again
          </button>
        </Alert>
      ) : !data ? (
        <p role="status" className="text-fg-secondary">
          Loading your people…
        </p>
      ) : data.results.length === 0 ? (
        <EmptyState
          title="No people or payees yet"
          body={canEdit ? "Use “Add people from my payments” to list everyone you pay by UPI." : "Ask the household owner to add people from your payments."}
        />
      ) : (
        <ProtoTable
          caption="People and businesses, with their UPI ids"
          columns={[{ h: "Name" }, { h: "They are" }, { h: "UPI ids" }, { h: "Action" }]}
          rows={data.results.map((p: PayeeRow) => [
            p.name,
            p.roles.length ? p.roles.join(", ") : "No role yet",
            p.upi_ids.map((u) => u.value).join(", ") || "None yet",
            <button key="a" type="button" className={BUTTON_SECONDARY} onClick={() => setOpenId(p.id)}>
              {canEdit ? "Add UPI id" : "Open"}
              <span className="sr-only"> for {p.name}</span>
            </button>,
          ])}
        />
      )}
      <Pager page={page} data={data} setPage={setPage} />
      {open ? <PayeeDetail person={open} canEdit={canEdit} onChanged={reload} onClose={() => setOpenId(null)} /> : null}
    </div>
  );
}

/** The prototype's Names and lending: Name seen, Payee, Payments, Owed to you, Action (Merge). */
export function PayeeNamesScreen() {
  const [page, setPage] = useState(1);
  const { data, error, reload } = usePayees("", page);
  const [target, setTarget] = useState<Record<string, string>>({});
  const [note, setNote] = useState("");
  const [undo, setUndo] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function merge(p: PayeeRow) {
    const into = target[p.id];
    const r = await f05<{ merge_id: string }>("POST", `/payees/${p.id}/merge`, { into_payee_id: into });
    if (!r.ok) return setProblem(r.message);
    setUndo(r.data.merge_id);
    setNote(`Merged ${p.name} into ${data?.results.find((x) => x.id === into)?.name}.`);
    reload();
  }
  async function undoMerge() {
    const r = await f05("POST", `/payees/merges/${undo}/undo`, {});
    if (r.ok) {
      setNote("Merge undone.");
      setUndo(null);
      reload();
    } else setProblem(r.message);
  }

  if (error)
    return (
      <Alert tone="danger" title="Couldn't load your payees">
        {error}
      </Alert>
    );
  if (!data)
    return (
      <p role="status" className="text-fg-secondary">
        Loading your payees…
      </p>
    );
  if (data.results.length === 0) return <EmptyState title="No names seen yet" body="Names appear here as statement lines are read." />;
  return (
    <div className="space-y-3">
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
      <p role="status" className="text-sm text-fg-secondary">
        {note}
        {undo ? (
          <button type="button" onClick={() => void undoMerge()} className="ml-2 underline">
            Undo merge
          </button>
        ) : null}
      </p>
      <ProtoTable
        caption="Names seen on statements"
        columns={[{ h: "Name seen" }, { h: "Payee" }, { h: "Payments", num: true }, { h: "Owed to you" }, { h: "Action" }]}
        rows={data.results.map((p) => [
          p.name_variants.length ? p.name_variants.join(", ") : p.name,
          p.name,
          p.entry_count ?? 0,
          p.balance ? balanceWords(p.balance) : "Nothing recorded",
          data.results.length > 1 ? (
            <span key="a" className="flex flex-wrap items-center gap-2">
              <label className="sr-only" htmlFor={`into-${p.id}`}>
                Merge {p.name} into
              </label>
              <select id={`into-${p.id}`} className={FIELD} value={target[p.id] ?? ""} onChange={(e) => setTarget((t) => ({ ...t, [p.id]: e.target.value }))}>
                <option value="">Choose a payee</option>
                {data.results
                  .filter((x) => x.id !== p.id)
                  .map((x) => (
                    <option key={x.id} value={x.id}>
                      {x.name}
                    </option>
                  ))}
              </select>
              <button type="button" disabled={!target[p.id]} className={BUTTON_SECONDARY} onClick={() => void merge(p)}>
                Merge<span className="sr-only"> {p.name}</span>
              </button>
            </span>
          ) : (
            "–"
          ),
        ])}
      />
      <Pager page={page} data={data} setPage={setPage} />
    </div>
  );
}
