"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { fileSize } from "@/components/Attachments";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";

const MAX_BYTES = 25 * 1024 * 1024;

/** Add a statement for an account: period, balances and, if you have it, the statement file (F02 US2). */
export function StatementForm({
  accountId,
  currency,
  today,
  supersedesId,
}: {
  accountId: string;
  currency: string;
  today: string;
  supersedesId?: string;
}) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  async function submit(form: HTMLFormElement) {
    const value = (name: string) => (form.elements.namedItem(name) as HTMLInputElement).value;
    const opening = parseAmountInput(value("opening"));
    const closing = parseAmountInput(value("closing"));
    if (!value("start") || !value("end")) {
      setProblem("Enter the first and last day the statement covers.");
      return;
    }
    if (opening === null || closing === null) {
      setProblem("Enter the opening and closing balances shown on the statement, like 12500.50.");
      return;
    }
    const file = (form.elements.namedItem("file") as HTMLInputElement).files?.[0];
    if (file && file.size > MAX_BYTES) {
      setProblem(`That file is ${fileSize(file.size)}. Files can be up to 25 MB.`);
      return;
    }
    setBusy(true);
    setProblem(null);
    const { data, error } = await api.POST("/statements", {
      params: { header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        account_id: accountId,
        period_start: value("start"),
        period_end: value("end"),
        opening_balance: { amount: opening, currency },
        closing_balance: { amount: closing, currency },
        ...(supersedesId ? { supersedes_id: supersedesId } : {}),
      },
    });
    if (error || !data) {
      setBusy(false);
      setProblem(problemText(error, "Couldn't add the statement. Check your connection and try again."));
      return;
    }
    if (file) {
      const body = new FormData();
      body.append("file", file);
      const attached = await api.POST("/statements/{statementId}/document", {
        params: { path: { statementId: data.id }, header: { "Idempotency-Key": newIdempotencyKey() } },
        headers: { "X-CSRFToken": csrfToken() },
        body: { file: file as unknown as string },
        bodySerializer: () => body,
      });
      if (attached.error) {
        setBusy(false);
        setProblem(`The statement was added, but the file wasn't attached. ${problemText(attached.error, "Try attaching it again.")}`);
        router.refresh();
        return;
      }
    }
    setBusy(false);
    key.current = newIdempotencyKey();
    form.reset();
    router.push(`/accounts/${accountId}/statements/${data.id}`);
    router.refresh();
  }

  return (
    <form
      noValidate
      className="grid gap-3 sm:grid-cols-3"
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
    >
      {problem ? (
        <div className="sm:col-span-3">
          <Alert tone="danger" title="Not added" live>
            {problem}
          </Alert>
        </div>
      ) : null}
      <div className="space-y-1">
        <label htmlFor="st-start" className="block text-sm font-medium">
          From
        </label>
        <input id="st-start" name="start" type="date" max={today} className={FIELD} />
      </div>
      <div className="space-y-1">
        <label htmlFor="st-end" className="block text-sm font-medium">
          To
        </label>
        <input id="st-end" name="end" type="date" max={today} className={FIELD} />
      </div>
      <div />
      <div className="space-y-1">
        <label htmlFor="st-opening" className="block text-sm font-medium">
          Opening balance
        </label>
        <input id="st-opening" name="opening" inputMode="decimal" className={`${FIELD} tabular text-right`} />
      </div>
      <div className="space-y-1">
        <label htmlFor="st-closing" className="block text-sm font-medium">
          Closing balance
        </label>
        <input id="st-closing" name="closing" inputMode="decimal" className={`${FIELD} tabular text-right`} />
      </div>
      <div className="space-y-1">
        <label htmlFor="st-file" className="block text-sm font-medium">
          Statement file (optional)
        </label>
        <input id="st-file" name="file" type="file" accept=".pdf,.jpg,.jpeg,.png,.heic" className={FIELD} />
      </div>
      <div className="sm:col-span-3">
        <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
          {busy ? "Adding…" : "Add statement"}
        </button>
      </div>
    </form>
  );
}
