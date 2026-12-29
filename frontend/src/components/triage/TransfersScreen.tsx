"use client";

import { useState } from "react";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { OutsideTab, useCall, type TransfersPanelProps } from "@/components/accounts/TransfersPanel";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { ProtoTable, StatusChip } from "@/components/ui/Page";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";

type Side = components["schemas"]["TransferSide"];
type Match = components["schemas"]["TransferMatch"];

// Sentences need plain text; table cells get the number with its eye button.
const accountText = (side: Side) => `${side.account.nickname}${side.account.last4 ? ` ··${side.account.last4}` : ""}`;
const accountName = (side: Side) => (
  <span key={side.account.id}>
    {side.account.nickname}
    {side.account.last4 ? <>{" "}<MaskedNumber accountId={side.account.id} last4={side.account.last4} compact /></> : null}
  </span>
);

/** The prototype's "All transfers": every pair with its state, then link two entries yourself. */
export function TransfersScreen(props: TransfersPanelProps) {
  const { proposals, autoLinked, linked, entries, outside, canEdit } = props;
  const { busy, problem, setProblem, call } = useCall();
  const [unlinking, setUnlinking] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [outflow, setOutflow] = useState("");
  const [inflow, setInflow] = useState("");

  const needsLook = new Set(autoLinked.map((m) => m.id));
  const pairs: Match[] = [...autoLinked, ...linked.filter((m) => !needsLook.has(m.id))];

  const post = (path: "confirm" | "dismiss", id: string) =>
    call(
      () =>
        path === "confirm"
          ? api.POST("/transfer-proposals/{proposalId}/confirm", {
              params: { path: { proposalId: id }, header: { "Idempotency-Key": newIdempotencyKey() } },
              headers: { "X-CSRFToken": csrfToken() },
              body: {},
            })
          : api.POST("/transfer-proposals/{proposalId}/dismiss", {
              params: { path: { proposalId: id } },
              headers: { "X-CSRFToken": csrfToken() },
            }),
      "Couldn't save this. Check your connection and try again.",
    );

  const keep = (id: string) =>
    call(
      () =>
        api.POST("/transfer-matches/{matchId}/review", {
          params: { path: { matchId: id } },
          headers: { "X-CSRFToken": csrfToken() },
        }),
      "Couldn't keep this link. Check your connection and try again.",
    );

  async function unlink(id: string) {
    const done = await call(
      () =>
        api.POST("/transfer-matches/{matchId}/unlink", {
          params: { path: { matchId: id }, header: { "Idempotency-Key": newIdempotencyKey() } },
          headers: { "X-CSRFToken": csrfToken() },
          body: { reason },
        }),
      "Couldn't unlink these. Say why, then try again.",
    );
    if (done) {
      setUnlinking(null);
      setReason("");
    }
  }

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

  const row = (from: Side, to: Side, state: React.ReactNode, actions: React.ReactNode) => [
    accountName(from),
    accountName(to),
    <Money key="m" value={from.amount} />,
    state,
    canEdit ? <div key="a" className="flex flex-wrap items-end gap-2">{actions}</div> : null,
  ];
  const button = (label: string, onClick: () => void, name: string) => (
    <button type="button" disabled={busy} className={BUTTON_SECONDARY} onClick={onClick}>
      {label}
      <span className="sr-only"> {name}</span>
    </button>
  );

  const rows = [
    ...proposals.map((p) => {
      const name = `${accountText(p.outflow)} to ${accountText(p.inflow)}`;
      return row(
        p.outflow,
        p.inflow,
        <StatusChip key="s" tone="warning">To confirm</StatusChip>,
        <>
          {button("Confirm transfer", () => void post("confirm", p.id), name)}
          {button("Not a transfer", () => void post("dismiss", p.id), name)}
        </>,
      );
    }),
    ...pairs.map((m) => {
      const name = `${accountText(m.outflow)} to ${accountText(m.inflow)}`;
      return row(
        m.outflow,
        m.inflow,
        <StatusChip key="s" tone="success">
          {m.method === "auto" ? "Linked automatically" : "Linked"}
        </StatusChip>,
        unlinking === m.id ? (
          <>
            <div className="space-y-1">
              <label htmlFor={`why-${m.id}`} className="block text-sm font-medium">
                Why unlink them?
              </label>
              <input id={`why-${m.id}`} value={reason} onChange={(e) => setReason(e.target.value)} className={FIELD} />
            </div>
            {button("Unlink", () => void unlink(m.id), name)}
          </>
        ) : (
          <>
            {needsLook.has(m.id) ? button("Keep this link", () => void keep(m.id), name) : null}
            {button("Unlink…", () => setUnlinking(m.id), name)}
          </>
        ),
      );
    }),
  ];

  return (
    <div className="space-y-6">
      {problem ? (
        <Alert tone="danger" title="Not done" live>
          {problem}
        </Alert>
      ) : null}
      <ProtoTable
        caption="Pairs of entries that are one move between your accounts"
        columns={[{ h: "Money left from" }, { h: "Money arrived in" }, { h: "Amount", num: true }, { h: "State" }, { h: "Action" }]}
        rows={rows}
      />
      {outside.length > 0 ? (
        <section aria-label="Outside transfers" className="space-y-2">
          <h2 className="text-lg font-semibold">Outside transfers</h2>
          <OutsideTab {...props} />
        </section>
      ) : null}
      {canEdit ? (
        <form
          noValidate
          aria-label="Link entries"
          className="max-w-reading space-y-3 rounded-card border border-line-subtle bg-surface p-4"
          onSubmit={(e) => {
            e.preventDefault();
            void link();
          }}
        >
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
          <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
            Link entries
          </button>
        </form>
      ) : null}
    </div>
  );
}
