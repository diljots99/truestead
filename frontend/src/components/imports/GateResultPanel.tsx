import { CircleAlert, CircleCheck, CircleDashed } from "lucide-react";

import { Money } from "@/components/Money";
import type { ImportDetail } from "@/lib/imports";

const CHECK_WORDS: Record<string, string> = {
  chain: "Every running balance matched",
  totals: "Opening balance plus the lines equals the closing balance",
  card_totals: "Previous balance plus the lines equals the amount due",
};

/** The balance check in plain words: pass, or where it breaks (FR-010, SC-003). */
export function GateResultPanel({ gate }: { gate: ImportDetail["gate"] }) {
  if (gate.status === "not_run") {
    return (
      <p className="flex items-center gap-2 text-sm text-fg-secondary">
        <CircleDashed aria-hidden="true" className="size-4" /> The balance check has not run yet.
      </p>
    );
  }
  if (gate.status === "pass") {
    return (
      <p className="flex items-center gap-2 text-sm">
        <CircleCheck aria-hidden="true" className="size-4" />
        <span>
          <strong>Adds up.</strong> {CHECK_WORDS[gate.check ?? ""] ?? "The lines match the statement's own balances."}
        </span>
      </p>
    );
  }
  return (
    <div role="status" className="space-y-1 rounded-control border border-danger-border bg-danger-bg p-3 text-sm text-danger-fg">
      <p className="flex items-center gap-2 font-medium">
        <CircleAlert aria-hidden="true" className="size-4" />
        This statement does not add up, so nothing was posted.
      </p>
      {gate.break_ordinal ? (
        <p>
          The balance first breaks at line {gate.break_ordinal}: expected <Money value={gate.expected} />, the statement
          shows <Money value={gate.found} />.
        </p>
      ) : (
        <p>
          Expected <Money value={gate.expected} />, the statement shows <Money value={gate.found} />.
        </p>
      )}
      {gate.note ? <p>{gate.note}.</p> : null}
    </div>
  );
}
