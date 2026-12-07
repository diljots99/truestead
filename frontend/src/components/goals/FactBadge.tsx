import type { FactStatus } from "@/lib/goals";

const WORDS: Record<FactStatus, string> = {
  Verified: "Verified: matches a statement",
  Derived: "Derived: worked out from your records",
  Inferred: "Inferred: our best reading",
  Unknown: "Unknown: not enough data",
};

/** The fact status as words (never colour alone). */
export function FactBadge({ status }: { status: FactStatus }) {
  return (
    <span className="rounded-control border border-line-subtle px-2 py-0.5 text-xs font-medium">
      {WORDS[status]}
    </span>
  );
}
