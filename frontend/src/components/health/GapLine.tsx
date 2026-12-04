import type { Gap } from "@/lib/health";

/** What would move a component to its next band, in words. Guidance only: it never changes records. */
export function GapLine({ gap }: { gap: Gap | null }) {
  if (gap === null) return null;
  return (
    <p className="text-sm text-fg-secondary">
      <span className="font-medium">Estimate:</span> {gap.statement}
    </p>
  );
}
