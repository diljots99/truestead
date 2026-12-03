"use client";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_SECONDARY } from "@/components/ui/field";

import { useAction } from "./useAction";

/** How a difference with a statement can be settled. Nothing is changed for you. */
export function ResolveButtons({ discrepancyId }: { discrepancyId: string }) {
  const { run, problem, busy } = useAction();
  const resolve = (status: string, note: string) =>
    run("POST", `/discrepancies/${discrepancyId}/resolve`, { status, note });
  return (
    <div className="mt-2 space-y-2">
      {problem ? (
        <Alert tone="danger" title="That wasn't saved" live>
          {problem}
        </Alert>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          disabled={busy}
          className={BUTTON_SECONDARY}
          onClick={() => void resolve("statement_wrong", "The statement is wrong")}
        >
          The statement is wrong
        </button>
        <button
          type="button"
          disabled={busy}
          className={BUTTON_SECONDARY}
          onClick={() => void resolve("dismissed_with_reason", "Dismissed by the owner")}
        >
          Dismiss
        </button>
      </div>
    </div>
  );
}

/** Undo a matched cash leg. */
export function UnmatchButton({ transactionId }: { transactionId: string }) {
  const { run, problem, busy } = useAction();
  return (
    <div className="mt-2 space-y-2">
      {problem ? (
        <Alert tone="danger" title="That wasn't undone" live>
          {problem}
        </Alert>
      ) : null}
      <button
        type="button"
        disabled={busy}
        className={BUTTON_SECONDARY}
        onClick={() => void run("POST", `/cash-legs/${transactionId}/unmatch`, {})}
      >
        Undo the match
      </button>
    </div>
  );
}

/** Link a cash leg to one of the bank lines that could be it. */
export function MatchButton({
  transactionId,
  entryId,
  lineNo,
}: {
  transactionId: string;
  entryId: string;
  lineNo: number;
}) {
  const { run, problem, busy } = useAction();
  return (
    <div className="mt-2 space-y-2">
      {problem ? (
        <Alert tone="danger" title="That wasn't matched" live>
          {problem}
        </Alert>
      ) : null}
      <button
        type="button"
        disabled={busy}
        className={BUTTON_SECONDARY}
        onClick={() =>
          void run("POST", `/cash-legs/${transactionId}/match`, { entry_id: entryId, line_no: lineNo })
        }
      >
        Match to bank line {lineNo}
      </button>
    </div>
  );
}
