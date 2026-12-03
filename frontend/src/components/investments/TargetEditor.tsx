"use client";

import { CircleAlert, CircleCheck } from "lucide-react";
import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { checkPercentTotal, parsePercent } from "@/lib/format/percent";

import { useAction } from "./useAction";

const CLASSES = ["equity", "debt", "hybrid", "gold", "deposits", "retirement", "other"];

/** Your target mix by asset class. The percentages must add up to exactly 100. */
export function TargetEditor({ today, current }: { today: string; current: Record<string, string> }) {
  const { run, problem, setProblem, busy } = useAction();
  const [values, setValues] = useState<Record<string, string>>(
    Object.fromEntries(CLASSES.map((c) => [c, current[c] ?? ""])),
  );
  const check = checkPercentTotal(Object.values(values));

  async function submit() {
    const parts: Record<string, string> = {};
    for (const [cls, text] of Object.entries(values)) {
      if (!text.trim()) continue;
      const parsed = parsePercent(text);
      if (parsed === null) {
        setProblem("Enter each target as a percentage, like 60 or 12.5.");
        return;
      }
      parts[cls] = parsed;
    }
    if (!check.ok) {
      setProblem(`The targets must add up to 100%: they ${check.text}.`);
      return;
    }
    await run("PUT", "/allocation/target", { effective_from: today, parts });
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
      className="max-w-reading space-y-3"
      noValidate
    >
      <h2 className="text-lg font-semibold">Your target</h2>
      {problem ? (
        <Alert tone="danger" title="Your target wasn't saved" live>
          {problem}
        </Alert>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        {CLASSES.map((cls) => (
          <label key={cls} className="space-y-1 text-sm">
            <span>{cls.charAt(0).toUpperCase() + cls.slice(1)} (%)</span>
            <input
              className={FIELD}
              inputMode="decimal"
              value={values[cls]}
              onChange={(e) => setValues({ ...values, [cls]: e.target.value })}
            />
          </label>
        ))}
      </div>
      <p className="inline-flex items-center gap-1 text-sm" aria-live="polite">
        {check.ok ? (
          <CircleCheck aria-hidden="true" className="size-4" />
        ) : (
          <CircleAlert aria-hidden="true" className="size-4" />
        )}
        Targets {check.text}
      </p>
      <div>
        <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
          {busy ? "Saving your target" : "Save your target"}
        </button>
      </div>
    </form>
  );
}
