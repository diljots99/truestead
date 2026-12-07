import { matchLabel, matchTone } from "@/lib/credit";

const TONES = {
  success: "border-success-border bg-success-bg text-success-fg",
  warning: "border-warning-border bg-warning-bg text-warning-fg",
  danger: "border-danger-border bg-danger-bg text-danger-fg",
  info: "border-info-border bg-info-bg text-info-fg",
};

/** How an account on the report compares with your records, as words with a tone. */
export function MatchBadge({ state }: { state: string }) {
  return (
    <span className={`inline-block rounded-control border px-2 py-0.5 text-sm ${TONES[matchTone(state)]}`}>
      {matchLabel(state)}
    </span>
  );
}
