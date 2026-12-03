"use client";

import Decimal from "decimal.js";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY } from "@/components/ui/field";
import { type CategoryChoice, type TriageItem, f05, inr } from "@/lib/f05";
import { type TriageAction, TriageCard } from "./TriageCard";

interface Decision {
  line_id: string;
  result: string;
  handoff?: string;
}

interface Preview {
  token: string;
  count: number;
  locked: number;
  categoryName: string;
  payeeName: string;
  payeeId: string;
  categoryId: string;
}

/**
 * The review queue: one card at a time, the month's remaining total, and "all from this payee" with
 * a preview before anything changes (FR-003, FR-017). A decision can be undone for the next action.
 */
export function TriageQueue({
  items,
  total,
  categories,
}: {
  items: TriageItem[];
  total: string;
  categories: CategoryChoice[];
}) {
  const router = useRouter();
  const [queue, setQueue] = useState(items);
  const [left, setLeft] = useState(total);
  const [last, setLast] = useState<string | null>(null);
  const [note, setNote] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [preview, setPreview] = useState<Preview | null>(null);
  const current = queue[0];

  async function decide(action: TriageAction, categoryId?: string) {
    const lineId = action === "undo" ? (last as string) : current.line_id;
    setBusy(true);
    setError(null);
    const result = await f05<{ results: Decision[] }>(
      "POST",
      "/triage/decisions",
      { decisions: [{ line_id: lineId, action, category_id: categoryId }] },
      "Couldn't save. Try again.",
    );
    setBusy(false);
    if (!result.ok) {
      setError(result.message);
      return;
    }
    const outcome = result.data.results[0];
    if (outcome.result === "handoff" && outcome.handoff) {
      router.push(outcome.handoff);
      return;
    }
    if (action === "undo") {
      setNote("Undone. The line is back in the queue.");
      setLast(null);
      router.refresh();
      return;
    }
    if (action === "skip") setQueue((q) => [...q.slice(1), q[0]]);
    else {
      setQueue((q) => q.slice(1));
      setLast(lineId);
      setNote(`Saved. ${current.description} is categorised.`);
    }
    if (action !== "skip") setLeft((t) => new Decimal(t).minus(current.amount).toFixed(2));
  }

  async function previewBulk(payee: { id: string; name: string }, categoryId: string) {
    setBusy(true);
    const result = await f05<{ token: string; count: number; locked: number }>(
      "POST",
      "/triage/bulk-preview",
      { payee_id: payee.id, category_id: categoryId },
      "Couldn't preview that. Try again.",
    );
    setBusy(false);
    if (!result.ok) {
      setError(result.message);
      return;
    }
    setPreview({
      ...result.data,
      payeeName: payee.name,
      payeeId: payee.id,
      categoryId,
      categoryName: categories.find((c) => c.category_id === categoryId)?.name ?? "this category",
    });
  }

  async function applyBulk(preview: Preview) {
    setBusy(true);
    const result = await f05<{ changed: number }>(
      "POST",
      "/triage/bulk-apply",
      { preview_id: preview.token },
      "Those lines changed since you looked. Preview again.",
    );
    setBusy(false);
    if (!result.ok) {
      setError(result.message);
      setPreview(null);
      return;
    }
    setNote(`Categorised ${result.data.changed} lines from ${preview.payeeName}.`);
    setQueue((q) => q.filter((i) => i.payee?.id !== preview.payeeId));
    setPreview(null);
    router.refresh();
  }

  if (!current) {
    return (
      <div className="rounded-card border border-line-subtle bg-surface p-6">
        <h2 className="text-xl font-semibold">Nothing left to categorise</h2>
        <p className="text-fg-secondary">Everything this month has a category.</p>
        <p role="status" className="mt-2 text-sm text-fg-secondary">
          {note}
        </p>
      </div>
    );
  }

  return (
    <div className="space-y-4">
      <p className="text-sm text-fg-secondary">
        {queue.length} to go · <Money value={inr(left)} flow="out" /> not yet categorised
      </p>
      <p role="status" aria-live="polite" className="text-sm text-fg-secondary">
        {note}
      </p>
      <TriageCard
        key={current.line_id}
        item={current}
        categories={categories}
        busy={busy}
        error={error}
        canUndo={last !== null}
        onDecide={(a, c) => void decide(a, c)}
      />
      {current.payee && current.suggestion?.category_id && current.same_payee_count > 1 ? (
        <button type="button" disabled={busy} onClick={() => void previewBulk(current.payee!, current.suggestion!.category_id!)} className={BUTTON_SECONDARY}>
          Use this for all {current.same_payee_count} from {current.payee.name}
        </button>
      ) : null}
      {preview ? (
        <Alert tone="info" title={`Categorise ${preview.count} lines as ${preview.categoryName}?`}>
          <p>
            {preview.count} lines from {preview.payeeName} will change.
            {preview.locked > 0 ? ` ${preview.locked} in locked months stay as they are.` : ""}
          </p>
          <div className="mt-2 flex gap-2">
            <button type="button" disabled={busy} onClick={() => void applyBulk(preview)} className={BUTTON_PRIMARY}>
              Categorise {preview.count}
            </button>
            <button type="button" onClick={() => setPreview(null)} className={BUTTON_SECONDARY}>
              Cancel
            </button>
          </div>
        </Alert>
      ) : null}
    </div>
  );
}
