"use client";

import { useState } from "react";

import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { parseDays, useSend } from "@/lib/useSend";

/** When to be reminded, for the whole household. Days before the due date, and days after if it is missed. */
export function ReminderRuleForm({
  before = [7, 2, 0],
  after = [1],
}: {
  before?: number[];
  after?: number[];
}) {
  const { send, problem } = useSend();
  const [early, setEarly] = useState(before.join(", "));
  const [late, setLate] = useState(after.join(", "));

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    await send("PUT", "/reminder-rules", {
      scope: "household",
      scope_ref: null,
      offsets_before: parseDays(early),
      overdue_offsets_after: parseDays(late).filter((d) => d >= 1),
    });
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="max-w-sm space-y-2">
      <h2 className="text-xl font-semibold">When to remind you</h2>
      <FormProblem text={problem} />
      <label htmlFor="rule-before" className="block text-sm font-medium">
        Days before it is due
      </label>
      <input id="rule-before" className={FIELD} value={early} onChange={(e) => setEarly(e.target.value)} />
      <label htmlFor="rule-after" className="block text-sm font-medium">
        Days after, if it is missed
      </label>
      <input id="rule-after" className={FIELD} value={late} onChange={(e) => setLate(e.target.value)} />
      <button type="submit" className={BUTTON_PRIMARY}>
        Save
      </button>
    </form>
  );
}
