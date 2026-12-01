"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { CategoryOption } from "@/lib/categories";
import { problemText } from "@/lib/categories";

/**
 * Change one line's category (FR-008). This adds a new tag version; the entry itself is unchanged,
 * so no correction is needed.
 */
export function Recategorise({
  entryId,
  lineNo,
  currentId,
  kind,
  categories,
}: {
  entryId: string;
  lineNo: number;
  currentId: string;
  kind: string;
  categories: CategoryOption[];
}) {
  const router = useRouter();
  const [choice, setChoice] = useState(currentId);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());
  const options = categories.filter((c) => c.kind === kind && c.active);
  const id = `category-${entryId}-${lineNo}`;

  async function save() {
    setBusy(true);
    setMessage(null);
    const { error } = await api.POST("/category-tags", {
      params: { header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { items: [{ entry_id: entryId, line_no: lineNo, category_id: choice }] },
    });
    setBusy(false);
    if (error) {
      setMessage({ ok: false, text: problemText(error, "Couldn't change the category. Try again.") });
      return;
    }
    key.current = newIdempotencyKey();
    setMessage({ ok: true, text: "Category changed. The earlier one stays in the history." });
    router.refresh();
  }

  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium">
        Category
      </label>
      <div className="flex flex-wrap gap-2">
        <select
          id={id}
          value={choice}
          onChange={(e) => setChoice(e.target.value)}
          className={`${FIELD} w-auto min-w-0 flex-1`}
        >
          {options.some((c) => c.id === currentId) ? null : <option value={currentId}>Uncategorised</option>}
          {options.map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
        </select>
        <button
          type="button"
          onClick={() => void save()}
          disabled={busy || choice === currentId}
          aria-busy={busy || undefined}
          className={BUTTON_SECONDARY}
        >
          {busy ? "Saving…" : "Change category"}
        </button>
      </div>
      <p
        role="status"
        className={`text-sm ${message?.ok === false ? "text-danger-fg" : "text-fg-secondary"}`}
      >
        {message?.text ?? ""}
      </p>
    </div>
  );
}
