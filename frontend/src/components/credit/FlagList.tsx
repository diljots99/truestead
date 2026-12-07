"use client";

import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { flagLabel, type FlagRow } from "@/lib/credit";
import { useSend } from "@/lib/useSend";

function Flag({ flag }: { flag: FlagRow }) {
  const { send, problem } = useSend();
  const settled = flag.state === "acknowledged" || flag.state === "dismissed";
  return (
    <li className="rounded-control border border-line-subtle p-3 text-sm">
      <p className="font-medium">{flagLabel(flag.kind)}</p>
      <p className="text-fg-secondary">
        {flag.state === "open" ? "Needs a look" : flag.state.replaceAll("_", " ")}
      </p>
      <FormProblem text={problem} />
      {settled ? null : (
        <div className="mt-2 flex flex-wrap gap-2">
          <button
            type="button"
            className={BUTTON_SECONDARY}
            onClick={() => void send("PATCH", `/credit/flags/${flag.id}`, { state: "acknowledged" })}
          >
            I have looked at this
          </button>
          <button
            type="button"
            className={BUTTON_SECONDARY}
            onClick={() => void send("PATCH", `/credit/flags/${flag.id}`, { state: "dismissed" })}
          >
            Dismiss
          </button>
        </div>
      )}
    </li>
  );
}

/** What the cross-check found. It reports, it never changes your records. */
export function FlagList({ flags }: { flags: FlagRow[] }) {
  if (flags.length === 0) {
    return <p className="text-fg-secondary">Nothing to look at on this report.</p>;
  }
  return (
    <ul className="space-y-2">
      {flags.map((f) => (
        <Flag key={f.id} flag={f} />
      ))}
    </ul>
  );
}
