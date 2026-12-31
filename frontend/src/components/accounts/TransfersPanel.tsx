"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { Tabs } from "@/components/ui/Tabs";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { components, paths } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";
import { displayDate } from "@/lib/dates";
import { CHOICES, reasonText } from "@/lib/transfers";

type Proposal = components["schemas"]["TransferProposal"];
type Match = components["schemas"]["TransferMatch"];
type Side = components["schemas"]["TransferSide"];
type BulkResults =
  paths["/transfer-proposals/bulk-confirm"]["post"]["responses"][200]["content"]["application/json"];

export interface Choice {
  id: string;
  name: string;
}
export interface EntryOption {
  id: string;
  label: string;
}

export interface TransfersPanelProps {
  proposals: Proposal[];
  autoLinked: Match[];
  linked: Match[];
  outside: Side[];
  entries: EntryOption[];
  expenseCategories: Choice[];
  incomeCategories: Choice[];
  people: Choice[];
  canEdit: boolean;
}

/** One call at a time, with the same error handling everywhere: say what went wrong, then refresh. */
export function useCall() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  async function call(send: () => Promise<{ error?: unknown }>, fallback: string): Promise<boolean> {
    setBusy(true);
    setProblem(null);
    const { error } = await send();
    setBusy(false);
    if (error) {
      setProblem(problemText(error, fallback));
      return false;
    }
    router.refresh();
    return true;
  }
  return { busy, problem, setProblem, call };
}

function SideView({ side, verb }: { side: Side; verb: string }) {
  return (
    <p>
      <span className="text-fg-secondary">{verb} </span>
      <strong>{side.account.nickname}</strong>
      {side.account.last4 ? <>{" "}<MaskedNumber accountId={side.account.id} last4={side.account.last4} compact /></> : null}
      {side.entry_date ? <span className="text-fg-secondary"> · {displayDate(side.entry_date)}</span> : null}{" "}
      <Money value={side.amount} />
      {side.description ? <span className="text-fg-muted"> · {side.description}</span> : null}
    </p>
  );
}

function Alerts({ problem }: { problem: string | null }) {
  return problem ? (
    <Alert tone="danger" title="Not done" live>
      {problem}
    </Alert>
  ) : null;
}

function CompetingNote({ count }: { count: number }) {
  if (count === 0) return null;
  return (
    <Alert tone="warning" title="Another entry could match too">
      {count === 1 ? "One other proposal uses one of these entries." : `${count} other proposals use one of these entries.`}{" "}
      Confirm only the one that is right.
    </Alert>
  );
}

function Empty({ children }: { children: string }) {
  return <p className="text-fg-secondary">{children}</p>;
}

// ------------------------------------------------------------------ proposals

function ProposalsTab({ proposals, canEdit }: { proposals: Proposal[]; canEdit: boolean }) {
  const { busy, problem, call } = useCall();
  const [picked, setPicked] = useState<string[]>([]);
  const [outcomes, setOutcomes] = useState<BulkResults | null>(null);

  async function bulk() {
    const { data, error } = await api.POST("/transfer-proposals/bulk-confirm", {
      params: { header: { "Idempotency-Key": newIdempotencyKey() } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { proposal_ids: picked },
    });
    setOutcomes(data ?? null);
    setPicked([]);
    return { error };
  }

  if (proposals.length === 0) return <Empty>No transfers are waiting for you to confirm.</Empty>;
  return (
    <div className="space-y-4">
      <Alerts problem={problem} />
      {outcomes ? (
        <Alert tone="info" title="Results">
          <ul>
            {outcomes.map((o) => (
              <li key={o.proposal_id}>
                {o.outcome === "linked"
                  ? "Linked"
                  : o.outcome === "stale"
                    ? "Skipped: it changed since you opened this page"
                    : `Not linked: ${o.problem?.detail ?? "something went wrong"}`}
              </li>
            ))}
          </ul>
        </Alert>
      ) : null}
      {canEdit ? (
        <button
          type="button"
          disabled={busy || picked.length === 0}
          className={BUTTON_PRIMARY}
          onClick={() => void call(bulk, "Couldn't confirm these. Check your connection and try again.")}
        >
          Confirm selected ({picked.length})
        </button>
      ) : null}
      <ul className="space-y-3">
        {proposals.map((p) => (
          <li key={p.id} className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
            <div className="flex items-start gap-3">
              {canEdit ? (
                <input
                  type="checkbox"
                  aria-label={`Select the transfer from ${p.outflow.account.nickname} to ${p.inflow.account.nickname}`}
                  checked={picked.includes(p.id)}
                  onChange={(e) => setPicked(e.target.checked ? [...picked, p.id] : picked.filter((id) => id !== p.id))}
                  className="mt-1"
                />
              ) : null}
              <div className="space-y-1">
                <SideView side={p.outflow} verb="Left" />
                <SideView side={p.inflow} verb="Arrived in" />
              </div>
            </div>
            <ul className="list-disc pl-6 text-sm text-fg-secondary">
              {p.reasons.map((r) => (
                <li key={r.code}>{reasonText(r)}</li>
              ))}
            </ul>
            <CompetingNote count={(p.competing_proposal_ids ?? []).length} />
            {canEdit ? (
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={busy}
                  className={BUTTON_PRIMARY}
                  onClick={() =>
                    void call(
                      () =>
                        api.POST("/transfer-proposals/{proposalId}/confirm", {
                          params: { path: { proposalId: p.id }, header: { "Idempotency-Key": newIdempotencyKey() } },
                          headers: { "X-CSRFToken": csrfToken() },
                          body: {},
                        }),
                      "Couldn't link these. Check your connection and try again.",
                    )
                  }
                >
                  Confirm transfer
                </button>
                <button
                  type="button"
                  disabled={busy}
                  className={BUTTON_SECONDARY}
                  onClick={() =>
                    void call(
                      () =>
                        api.POST("/transfer-proposals/{proposalId}/dismiss", {
                          params: { path: { proposalId: p.id } },
                          headers: { "X-CSRFToken": csrfToken() },
                        }),
                      "Couldn't dismiss this. Check your connection and try again.",
                    )
                  }
                >
                  Not a transfer
                </button>
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

// ------------------------------------------------------------------ linked and auto-linked

function MatchesTab({ matches, review, canEdit }: { matches: Match[]; review: boolean; canEdit: boolean }) {
  const { busy, problem, call } = useCall();
  const [unlinking, setUnlinking] = useState<string | null>(null);
  const [reason, setReason] = useState("");

  if (matches.length === 0) {
    return <Empty>{review ? "Nothing was linked automatically that still needs a look." : "No linked transfers yet."}</Empty>;
  }
  return (
    <div className="space-y-4">
      <Alerts problem={problem} />
      <ul className="space-y-3">
        {matches.map((m) => (
          <li key={m.id} className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
            <SideView side={m.outflow} verb="Left" />
            <SideView side={m.inflow} verb="Arrived in" />
            <p className="text-sm text-fg-secondary">
              {m.method === "auto" ? "Linked automatically" : m.method === "manual" ? "Linked by you" : "Linked after you confirmed it"}
              {m.fee_entry_id ? ", with the difference recorded as a fee" : ""}
            </p>
            {canEdit ? (
              <div className="flex flex-wrap items-end gap-2">
                {review ? (
                  <button
                    type="button"
                    disabled={busy}
                    className={BUTTON_PRIMARY}
                    onClick={() =>
                      void call(
                        () =>
                          api.POST("/transfer-matches/{matchId}/review", {
                            params: { path: { matchId: m.id } },
                            headers: { "X-CSRFToken": csrfToken() },
                          }),
                        "Couldn't keep this link. Check your connection and try again.",
                      )
                    }
                  >
                    Keep this link
                  </button>
                ) : null}
                {unlinking === m.id ? (
                  <>
                    <div className="space-y-1">
                      <label htmlFor={`why-${m.id}`} className="block text-sm font-medium">
                        Why unlink them?
                      </label>
                      <input id={`why-${m.id}`} value={reason} onChange={(e) => setReason(e.target.value)} className={FIELD} />
                    </div>
                    <button
                      type="button"
                      disabled={busy}
                      className={BUTTON_SECONDARY}
                      onClick={() =>
                        void call(
                          () =>
                            api.POST("/transfer-matches/{matchId}/unlink", {
                              params: { path: { matchId: m.id }, header: { "Idempotency-Key": newIdempotencyKey() } },
                              headers: { "X-CSRFToken": csrfToken() },
                              body: { reason },
                            }),
                          "Couldn't unlink these. Check your connection and try again.",
                        ).then((done) => {
                          if (done) setUnlinking(null);
                        })
                      }
                    >
                      Unlink
                    </button>
                  </>
                ) : (
                  <button type="button" className={BUTTON_SECONDARY} onClick={() => setUnlinking(m.id)}>
                    Unlink…
                  </button>
                )}
              </div>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

// ------------------------------------------------------------------ outside transfers

function OutsideRow({
  side,
  expenseCategories,
  incomeCategories,
  people,
  canEdit,
}: {
  side: Side;
  expenseCategories: Choice[];
  incomeCategories: Choice[];
  people: Choice[];
  canEdit: boolean;
}) {
  const { busy, problem, setProblem, call } = useCall();
  const sent = side.direction === "out";
  const options = CHOICES.filter((c) => c.sent === sent);
  const [choice, setChoice] = useState(options[0].value);
  const [categoryId, setCategoryId] = useState("");
  const [personId, setPersonId] = useState("");
  const needs = CHOICES.find((c) => c.value === choice)?.needs;
  const categories = choice === "gift_received" || choice === "income" ? incomeCategories : expenseCategories;

  async function save() {
    if (needs === "category" && !categoryId) {
      setProblem("Choose a category.");
      return;
    }
    if (needs === "person" && !personId) {
      setProblem("Choose who the loan is with.");
      return;
    }
    await call(
      () =>
        api.POST("/outside-transfers/{entryId}/classify", {
          params: { path: { entryId: side.entry_id }, header: { "Idempotency-Key": newIdempotencyKey() } },
          headers: { "X-CSRFToken": csrfToken() },
          body: {
            choice: choice as "expense",
            ...(needs === "category" ? { category_id: categoryId } : { person_id: personId }),
          },
        }),
      "Couldn't save this. Check your connection and try again.",
    );
  }

  return (
    <li className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
      <SideView side={side} verb={sent ? "Left" : "Arrived in"} />
      <Alerts problem={problem} />
      {canEdit ? (
        <div className="flex flex-wrap items-end gap-3">
          <div className="space-y-1">
            <label htmlFor={`choice-${side.entry_id}`} className="block text-sm font-medium">
              What was it?
            </label>
            <select
              id={`choice-${side.entry_id}`}
              value={choice}
              onChange={(e) => {
                setChoice(e.target.value);
                setCategoryId("");
              }}
              className={FIELD}
            >
              {options.map((c) => (
                <option key={c.value} value={c.value}>
                  {c.label}
                </option>
              ))}
            </select>
          </div>
          {needs === "category" ? (
            <div className="space-y-1">
              <label htmlFor={`category-${side.entry_id}`} className="block text-sm font-medium">
                Category
              </label>
              <select id={`category-${side.entry_id}`} value={categoryId} onChange={(e) => setCategoryId(e.target.value)} className={FIELD}>
                <option value="">Choose…</option>
                {categories.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
          ) : (
            <div className="space-y-1">
              <label htmlFor={`person-${side.entry_id}`} className="block text-sm font-medium">
                Who with?
              </label>
              <select id={`person-${side.entry_id}`} value={personId} onChange={(e) => setPersonId(e.target.value)} className={FIELD}>
                <option value="">Choose…</option>
                {people.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </div>
          )}
          <button type="button" disabled={busy} className={BUTTON_PRIMARY} onClick={() => void save()}>
            Save
          </button>
        </div>
      ) : null}
    </li>
  );
}

export function OutsideTab(props: Omit<TransfersPanelProps, "proposals" | "autoLinked" | "linked" | "entries">) {
  if (props.outside.length === 0) return <Empty>No money is waiting for you to say what it was.</Empty>;
  return (
    <div className="space-y-3">
      <p className="max-w-reading text-fg-secondary">
        These moved to or from an account you don&apos;t track here. Say what each was so it is counted correctly.
      </p>
      <ul className="space-y-3">
        {props.outside.map((side) => (
          <OutsideRow key={side.entry_id} side={side} {...props} />
        ))}
      </ul>
    </div>
  );
}

// ------------------------------------------------------------------ manual link

function ManualLink({ entries }: { entries: EntryOption[] }) {
  const { busy, problem, setProblem, call } = useCall();
  const [outflow, setOutflow] = useState("");
  const [inflow, setInflow] = useState("");

  async function link() {
    if (!outflow || !inflow) {
      setProblem("Choose the entry the money left from and the one it arrived in.");
      return;
    }
    await call(
      () =>
        api.POST("/transfer-matches", {
          params: { header: { "Idempotency-Key": newIdempotencyKey() } },
          headers: { "X-CSRFToken": csrfToken() },
          body: { outflow_entry_id: outflow, inflow_entry_id: inflow },
        }),
      "Couldn't link these. Check your connection and try again.",
    );
  }

  return (
    <section aria-labelledby="manual-heading" className="space-y-3">
      <h2 id="manual-heading" className="text-lg font-semibold">
        Link two entries yourself
      </h2>
      <p className="max-w-reading text-fg-secondary">
        For a transfer that took longer than the matching window, such as a cheque.
      </p>
      <Alerts problem={problem} />
      <div className="grid gap-3 sm:grid-cols-2">
        {[
          { id: "manual-out", label: "Money left from", value: outflow, set: setOutflow },
          { id: "manual-in", label: "Money arrived in", value: inflow, set: setInflow },
        ].map((f) => (
          <div key={f.id} className="space-y-1">
            <label htmlFor={f.id} className="block text-sm font-medium">
              {f.label}
            </label>
            <select id={f.id} value={f.value} onChange={(e) => f.set(e.target.value)} className={FIELD}>
              <option value="">Choose an entry…</option>
              {entries.map((e) => (
                <option key={e.id} value={e.id}>
                  {e.label}
                </option>
              ))}
            </select>
          </div>
        ))}
      </div>
      <button type="button" disabled={busy} className={BUTTON_SECONDARY} onClick={() => void link()}>
        Link these two
      </button>
    </section>
  );
}

// ------------------------------------------------------------------ the page body

export function TransfersPanel(props: TransfersPanelProps) {
  return (
    <div className="space-y-8">
      <Tabs
        label="Transfers"
        tabs={[
          { id: "proposals", label: "To confirm", count: props.proposals.length },
          { id: "auto", label: "Linked automatically", count: props.autoLinked.length },
          { id: "outside", label: "Outside transfers", count: props.outside.length },
          { id: "linked", label: "Linked" },
        ]}
        render={(id) =>
          id === "proposals" ? (
            <ProposalsTab proposals={props.proposals} canEdit={props.canEdit} />
          ) : id === "auto" ? (
            <MatchesTab matches={props.autoLinked} review canEdit={props.canEdit} />
          ) : id === "outside" ? (
            <OutsideTab {...props} />
          ) : (
            <MatchesTab matches={props.linked} review={false} canEdit={props.canEdit} />
          )
        }
      />
      {props.canEdit ? <ManualLink entries={props.entries} /> : null}
    </div>
  );
}
