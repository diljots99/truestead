import { Hourglass } from "lucide-react";

/** Marks a one-sided transfer still waiting for its other side (icon + words, never colour alone). */
export function AwaitingCounterpartBadge({ awaiting }: { awaiting: boolean | undefined }) {
  if (!awaiting) return null;
  return (
    <span
      title="Only one side of this transfer is recorded. Record the other side, then link them."
      className="inline-flex min-h-6 items-center gap-1 rounded-badge border border-dashed border-fact-unknown-border bg-fact-unknown-bg px-2 text-xs text-fact-unknown-fg"
    >
      <Hourglass aria-hidden="true" className="size-3.5" />
      Awaiting the other side
    </span>
  );
}
