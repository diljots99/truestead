"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useRef, useState } from "react";

import { Money } from "@/components/Money";
import { type ReviewRow } from "@/components/ledger/BulkCategorise";
import { type PayeeChoice, PayeeLink } from "@/components/triage/PayeeLink";
import { Alert } from "@/components/ui/Alert";
import { useOptionalToast } from "@/components/ui/Toast";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { CategoryOption } from "@/lib/categories";
import { problemText } from "@/lib/categories";
import { displayDate } from "@/lib/dates";
import { f05 } from "@/lib/f05";

const rowKey = (r: ReviewRow) => `${r.entryId}:${r.lineNo}`;

/**
 * The prototype's review queue: the waiting lines on the left, the chosen one on the right with one-tap
 * categories (keys 1 to 6), J and K to move, Z to undo, and Select all with a bulk category.
 */
export function ReviewPane({
  rows,
  categories,
  uncategorised,
  payees,
}: {
  rows: ReviewRow[];
  categories: CategoryOption[];
  uncategorised: { expense: string; income: string };
  /** People and businesses to link to; without it the payee field is not shown. */
  payees?: PayeeChoice[];
}) {
  const router = useRouter();
  const toaster = useOptionalToast();
  const [cursor, setCursor] = useState(0);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [bulkCategory, setBulkCategory] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  /** The line whose "do this for every…" box is ticked, so it never carries over to the next line. */
  const [rememberKey, setRememberKey] = useState<string | null>(null);
  const last = useRef<{
    items: { entry_id: string; line_no: number; category_id: string }[];
    ruleId: string | null;
  } | null>(null);

  const current = rows[Math.min(cursor, rows.length - 1)];
  const optionsFor = (kind: "expense" | "income") => categories.filter((c) => c.kind === kind && c.active);
  const currentKind = current?.kind;
  const quick = useMemo(
    () => (currentKind ? categories.filter((c) => c.kind === currentKind && c.active).slice(0, 6) : []),
    [currentKind, categories],
  );
  const chosen = rows.filter((r) => selected.has(rowKey(r)));
  const kinds = new Set(chosen.map((r) => r.kind));
  const bulkKind = kinds.size === 1 ? [...kinds][0] : null;
  const same = current?.description
    ? rows.filter((r) => r.description === current.description && r.kind === current.kind)
    : [];
  const remember = current !== undefined && rememberKey === rowKey(current);

  async function send(items: { entry_id: string; line_no: number; category_id: string }[]) {
    return api.POST("/category-tags", {
      params: { header: { "Idempotency-Key": newIdempotencyKey() } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { items },
    });
  }

  async function categorise(targets: ReviewRow[], categoryId: string, name: string, everyOne = false) {
    if (targets.length === 0 || busy) return;
    const lines = everyOne ? same : targets;
    setBusy(true);
    setProblem(null);
    const { error } = await send(lines.map((r) => ({ entry_id: r.entryId, line_no: r.lineNo, category_id: categoryId })));
    if (error) {
      setBusy(false);
      setProblem(problemText(error, "Couldn't categorise this. Nothing was changed; try again."));
      return;
    }
    let ruleId: string | null = null;
    let label = `Categorised ${lines.length} as ${name}.`;
    if (everyOne) {
      const rule = await f05<{ id: string }>("POST", "/categorisation/rules", {
        conditions: [
          { kind: "narration_contains", value: lines[0].description },
          { kind: "direction_is", value: lines[0].kind === "income" ? "credit" : "debit" },
        ],
        category_id: categoryId,
      });
      if (rule.ok) {
        ruleId = rule.data.id;
        label = `${lines.length} set to ${name} and a rule saved.`;
      } else label = `${lines.length} set to ${name}. The rule was not saved: ${rule.message}`;
    }
    setBusy(false);
    const back = lines.map((r) => ({ entry_id: r.entryId, line_no: r.lineNo, category_id: uncategorised[r.kind] }));
    last.current = { items: back, ruleId };
    toaster?.toast(label, { undo: () => undo() });
    setSelected(new Set());
    setBulkCategory("");
    setRememberKey(null);
    router.refresh();
  }

  /** A choice made on the selected line: it covers every matching line when the box is ticked. */
  const pick = (categoryId: string, name: string) => void categorise([current!], categoryId, name, remember);

  async function undo() {
    const prev = last.current;
    if (!prev) return;
    const result = await send(prev.items);
    if (result.error) setProblem("Couldn't undo. Nothing was changed.");
    else {
      if (prev.ruleId) await f05("DELETE", `/categorisation/rules/${prev.ruleId}`);
      last.current = null;
    }
    router.refresh();
  }

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      const t = event.target as HTMLElement | null;
      if (event.ctrlKey || event.metaKey || event.altKey) return;
      if (t && (t.tagName === "INPUT" || t.tagName === "SELECT" || t.tagName === "TEXTAREA")) return;
      const k = event.key.toLowerCase();
      if (k === "j") setCursor((c) => Math.min(c + 1, rows.length - 1));
      else if (k === "k") setCursor((c) => Math.max(c - 1, 0));
      else if (k === "z") void undo();
      else if (/^[1-6]$/.test(k) && current) {
        const choice = quick[Number(k) - 1];
        if (choice) pick(choice.id, choice.name);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const allChecked = rows.length > 0 && chosen.length === rows.length;
  if (!current) return null;
  return (
    <div className="space-y-3">
      <p className="text-sm text-fg-secondary">
        Keys: <kbd>J</kbd> next, <kbd>K</kbd> previous, <kbd>1</kbd> to <kbd>6</kbd> category, <kbd>Z</kbd> undo.
      </p>
      {problem ? (
        <Alert tone="danger" title="Nothing was changed" live>
          {problem}
        </Alert>
      ) : null}
      <div className="grid gap-4 lg:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]">
        <section aria-label="Waiting transactions" className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-semibold">{rows.length} waiting</h2>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                className="size-4"
                checked={allChecked}
                onChange={() => setSelected(allChecked ? new Set() : new Set(rows.map(rowKey)))}
              />
              Select all
            </label>
          </div>
          {chosen.length > 0 ? (
            <div className="flex flex-wrap items-end gap-2">
              <label className="sr-only" htmlFor="bulk-cat">
                Category for selected
              </label>
              <select
                id="bulk-cat"
                className={FIELD}
                value={bulkCategory}
                disabled={!bulkKind}
                onChange={(e) => setBulkCategory(e.target.value)}
              >
                <option value="">{bulkKind ? "Choose a category" : "Select only money out, or only money in"}</option>
                {bulkKind ? optionsFor(bulkKind).map((c) => <option key={c.id} value={c.id}>{c.name}</option>) : null}
              </select>
              <button
                type="button"
                className={BUTTON_PRIMARY}
                disabled={busy || !bulkKind || !bulkCategory}
                onClick={() =>
                  void categorise(chosen, bulkCategory, categories.find((c) => c.id === bulkCategory)?.name ?? "the category")
                }
              >
                Categorise {chosen.length}
              </button>
            </div>
          ) : null}
          <ul className="max-h-[32rem] divide-y divide-line-subtle overflow-y-auto">
            {rows.map((r, i) => (
              <li key={rowKey(r)} className="flex items-center gap-2 py-1">
                <input
                  type="checkbox"
                  className="size-4 shrink-0"
                  checked={selected.has(rowKey(r))}
                  aria-label={`Select ${r.summary} ${displayDate(r.date)}`}
                  onChange={() => {
                    const next = new Set(selected);
                    if (!next.delete(rowKey(r))) next.add(rowKey(r));
                    setSelected(next);
                    setBulkCategory("");
                  }}
                />
                <button
                  type="button"
                  onClick={() => setCursor(i)}
                  aria-current={i === Math.min(cursor, rows.length - 1) ? "true" : undefined}
                  className="flex min-h-10 flex-1 items-center justify-between gap-2 rounded-control px-2 text-left hover:bg-surface-sunken aria-[current=true]:bg-selected"
                >
                  <span>
                    {r.summary}
                    <br />
                    <span className="text-xs text-fg-secondary">{displayDate(r.date)}</span>
                  </span>
                  <Money value={r.amount} flow={r.kind === "income" ? "in" : "out"} />
                </button>
              </li>
            ))}
          </ul>
        </section>
        <section aria-label="Selected transaction" className="space-y-3 rounded-card border border-line-subtle bg-surface p-4 lg:sticky lg:top-4 lg:self-start">
          <h2 className="text-base font-semibold">{current.summary}</h2>
          <p className="font-serif text-3xl font-semibold">
            <Money value={current.amount} flow={current.kind === "income" ? "in" : "out"} />
          </p>
          <p className="text-sm text-fg-secondary">{displayDate(current.date)}</p>
          <h3 className="text-sm font-medium">Choose a category</h3>
          <div className="flex flex-wrap gap-2">
            {quick.map((c, i) => (
              <button
                key={c.id}
                type="button"
                disabled={busy}
                onClick={() => pick(c.id, c.name)}
                className="inline-flex min-h-9 items-center gap-1 rounded-control border border-line-input px-3 text-sm hover:bg-surface-sunken"
              >
                <kbd>{i + 1}</kbd> {c.name}
              </button>
            ))}
          </div>
          <div className="space-y-1">
            <label htmlFor="any-cat" className="block text-sm font-medium">
              Or any other category
            </label>
            <select
              id="any-cat"
              className={FIELD}
              value=""
              disabled={busy}
              onChange={(e) => {
                const c = categories.find((x) => x.id === e.target.value);
                if (c) pick(c.id, c.name);
              }}
            >
              <option value="">Choose…</option>
              {optionsFor(current.kind).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          {payees ? <PayeeLink key={current.entryId} entryId={current.entryId} payees={payees} /> : null}
          {current.description ? (
            <label className="flex items-start gap-2 text-sm">
              <input
                type="checkbox"
                className="mt-0.5 size-4 shrink-0"
                checked={remember}
                onChange={(e) => setRememberKey(e.target.checked ? rowKey(current) : null)}
              />
              <span>
                Do this for every “{current.description}” ({same.length} waiting) and new ones
              </span>
            </label>
          ) : null}
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              onClick={() => setCursor((c) => Math.min(c + 1, rows.length - 1))}
              className="inline-flex min-h-9 items-center rounded-control border border-line-input px-3 text-sm hover:bg-surface-sunken"
            >
              Skip
            </button>
            <Link
              href={`/entries/${current.entryId}`}
              className="inline-flex min-h-9 items-center px-3 text-sm text-fg-link underline"
            >
              Split or edit
            </Link>
          </div>
        </section>
      </div>
    </div>
  );
}
