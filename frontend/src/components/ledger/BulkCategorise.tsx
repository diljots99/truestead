"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { useOptionalToast } from "@/components/ui/Toast";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { ApiMoney } from "@/lib/format/money";
import type { CategoryOption } from "@/lib/categories";
import { problemText } from "@/lib/categories";
import { displayDate } from "@/lib/dates";

export interface ReviewRow {
  entryId: string;
  lineNo: number;
  summary: string;
  /** The statement's own words, for "do this for every…"; absent when there are none. */
  description?: string;
  date: string;
  kind: "expense" | "income";
  amount: ApiMoney | undefined;
}

const KIND_WORDS = { expense: "money out", income: "money in" } as const;

/** The review list with row selection and "Categorise N as…" (patterns.md "Review", FR-017). */
export function BulkCategorise({
  rows,
  categories,
  uncategorised,
}: {
  rows: ReviewRow[];
  categories: CategoryOption[];
  /** The "Uncategorised" category id per kind. When given (new design), a bulk action offers Undo. */
  uncategorised?: { expense: string; income: string };
}) {
  const router = useRouter();
  const toaster = useOptionalToast();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [category, setCategory] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  const rowKey = (r: ReviewRow) => `${r.entryId}:${r.lineNo}`;
  const chosen = rows.filter((r) => selected.has(rowKey(r)));
  const kinds = new Set(chosen.map((r) => r.kind));
  const kind = kinds.size === 1 ? [...kinds][0] : null;
  const options = kind ? categories.filter((c) => c.kind === kind && c.active) : [];
  const allChecked = rows.length > 0 && chosen.length === rows.length;

  function toggle(r: ReviewRow) {
    const next = new Set(selected);
    if (next.has(rowKey(r))) next.delete(rowKey(r));
    else next.add(rowKey(r));
    setSelected(next);
    setCategory("");
    setDone(null);
  }

  async function apply() {
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST("/category-tags", {
      params: { header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        items: chosen.map((r) => ({ entry_id: r.entryId, line_no: r.lineNo, category_id: category })),
      },
    });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't categorise these. Nothing was changed; try again."));
      return;
    }
    key.current = newIdempotencyKey();
    const name = options.find((c) => c.id === category)?.name ?? "the category";
    setDone(`Categorised ${chosen.length} as ${name}.`);
    if (toaster && uncategorised && kind) {
      const items = chosen.map((r) => ({ entry_id: r.entryId, line_no: r.lineNo, category_id: uncategorised[kind] }));
      toaster.toast(`Categorised ${chosen.length} as ${name}.`, {
        undo: async () => {
          const back = await api.POST("/category-tags", {
            params: { header: { "Idempotency-Key": newIdempotencyKey() } },
            headers: { "X-CSRFToken": csrfToken() },
            body: { items },
          });
          setDone(back.error ? "Couldn't undo. Nothing was changed." : "Undone. The lines are back in One at a time.");
          router.refresh();
        },
      });
    }
    setSelected(new Set());
    setCategory("");
    router.refresh();
  }

  return (
    <div className="space-y-3">
      {problem ? (
        <Alert tone="danger" title="Nothing was changed" live>
          {problem}
        </Alert>
      ) : null}
      <p role="status" className="text-sm text-fg-secondary">
        {done ?? ""}
      </p>
      <div className="flex flex-wrap items-end gap-3 rounded-card border border-line-subtle bg-surface-sunken p-3">
        <label className="flex min-h-10 items-center gap-2 text-sm font-medium">
          <input
            type="checkbox"
            checked={allChecked}
            onChange={() => {
              setSelected(allChecked ? new Set() : new Set(rows.map(rowKey)));
              setCategory("");
            }}
            className="size-4"
          />
          Select all
        </label>
        <div className="min-w-48 flex-1 space-y-1">
          <label htmlFor="bulk-category" className="block text-sm font-medium">
            Category
          </label>
          <select
            id="bulk-category"
            value={category}
            disabled={!kind}
            onChange={(e) => setCategory(e.target.value)}
            aria-describedby="bulk-hint"
            className={FIELD}
          >
            <option value="">Choose a category</option>
            {options.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </div>
        <button
          type="button"
          onClick={() => void apply()}
          disabled={busy || !kind || !category}
          aria-busy={busy || undefined}
          className={BUTTON_PRIMARY}
        >
          {busy ? "Categorising…" : `Categorise ${chosen.length}`}
        </button>
        <p id="bulk-hint" className="w-full text-sm text-fg-muted">
          {chosen.length === 0
            ? "Select entries to categorise them together."
            : kind
              ? `${chosen.length} selected, all ${KIND_WORDS[kind]}.`
              : "Select only money out, or only money in, to categorise them together."}
        </p>
      </div>
      <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
        {rows.map((r) => (
          <li key={rowKey(r)} className="flex min-h-12 items-center gap-3 px-4 py-2">
            <input
              type="checkbox"
              checked={selected.has(rowKey(r))}
              onChange={() => toggle(r)}
              aria-label={`Select: ${r.summary}`}
              className="size-4 shrink-0"
            />
            <div className="min-w-0 flex-1">
              <Link
                href={`/entries/${r.entryId}`}
                className="font-medium text-fg-link underline hover:text-fg-link-hover"
              >
                {r.summary}
              </Link>
              <p className="text-xs text-fg-muted">{displayDate(r.date)}</p>
            </div>
            <Money value={r.amount} flow={r.kind === "income" ? "in" : "out"} />
          </li>
        ))}
      </ul>
    </div>
  );
}
