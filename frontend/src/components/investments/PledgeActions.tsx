"use client";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_SECONDARY, FIELD } from "@/components/ui/field";

import { useAction } from "./useAction";

/** Pledge a gold or silver item to a loan, or release it. A pledged item can't be sold. */
export function PledgeActions({ itemId, pledged, today }: { itemId: string; pledged: boolean; today: string }) {
  const { run, problem, setProblem, busy } = useAction();

  async function submit(form: HTMLFormElement) {
    const value = (name: string) => (form.elements.namedItem(name) as HTMLInputElement).value.trim();
    if (pledged) {
      await run("POST", `/metal-items/${itemId}/release`, { on: value("on") });
      return;
    }
    if (!value("loan")) {
      setProblem("Enter the loan this item is pledged to.");
      return;
    }
    await run("POST", `/metal-items/${itemId}/pledge`, { loan_id: value("loan"), from_date: value("on") });
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
      className="flex flex-wrap items-end gap-2"
      noValidate
    >
      {problem ? (
        <Alert tone="danger" title="That wasn't saved" live>
          {problem}
        </Alert>
      ) : null}
      {pledged ? null : (
        <label className="space-y-1 text-sm">
          <span>Loan reference</span>
          <input name="loan" className={FIELD} />
        </label>
      )}
      <label className="space-y-1 text-sm">
        <span>{pledged ? "Released on" : "Pledged from"}</span>
        <input name="on" type="date" defaultValue={today} className={FIELD} />
      </label>
      <button type="submit" disabled={busy} className={BUTTON_SECONDARY}>
        {pledged ? "Release from loan" : "Pledge to a loan"}
      </button>
    </form>
  );
}
