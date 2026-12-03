"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";

/** Record a value you know (a statement) or an estimate. An estimate needs what it is based on and
 * is labelled "owner estimate" wherever it is shown. */
export function StatedValueForm({ holdingId }: { holdingId: string }) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  async function submit(form: HTMLFormElement) {
    const value = (name: string) => (form.elements.namedItem(name) as HTMLInputElement).value;
    const amount = parseAmountInput(value("amount"));
    const kind = value("kind");
    if (!value("as_of") || amount === null) {
      setProblem("Enter the date and the value, like 125000.00.");
      return;
    }
    if (kind === "owner_estimate" && !value("basis").trim()) {
      setProblem("Say what your estimate is based on.");
      return;
    }
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST(
      "/investments/holdings/{holdingId}/stated-values" as never,
      {
        params: { path: { holdingId }, header: { "Idempotency-Key": key.current } },
        headers: { "X-CSRFToken": csrfToken() },
        body: {
          as_of: value("as_of"),
          amount,
          source_kind: kind,
          basis_note: kind === "owner_estimate" ? value("basis").trim() : undefined,
        },
      } as never,
    );
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't save the value. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    form.reset();
    router.refresh();
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
      className="max-w-reading space-y-3"
      noValidate
    >
      <h2 className="text-lg font-semibold">Record a value</h2>
      {problem ? (
        <Alert tone="danger" title="This value wasn't saved" live>
          {problem}
        </Alert>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1 text-sm">
          <span>As of</span>
          <input name="as_of" type="date" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Value (₹)</span>
          <input name="amount" inputMode="decimal" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Where it comes from</span>
          <select name="kind" className={FIELD} defaultValue="statement">
            <option value="statement">A statement</option>
            <option value="owner_estimate">My own estimate</option>
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span>What the estimate is based on</span>
          <input name="basis" className={FIELD} />
        </label>
      </div>
      <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
        {busy ? "Saving the value" : "Save the value"}
      </button>
    </form>
  );
}
