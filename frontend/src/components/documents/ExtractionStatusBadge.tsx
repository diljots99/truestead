import { CircleAlert, CircleCheck, Clock, FileQuestion, Lock, TriangleAlert } from "lucide-react";

import { EXTRACTION_WORDS } from "@/lib/documents";

const ICONS = {
  pending: Clock,
  done: CircleCheck,
  partial: TriangleAlert,
  failed: CircleAlert,
  no_text: FileQuestion,
  locked: Lock,
} as const;

/** Text-reading status as icon plus word, never colour alone (DESIGN_RULES §4). */
export function ExtractionStatusBadge({ status }: { status: string }) {
  const Icon = ICONS[status as keyof typeof ICONS] ?? Clock;
  return (
    <span className="inline-flex items-center gap-1 rounded-badge border border-line-subtle px-2 text-xs text-fg-secondary">
      <Icon aria-hidden="true" className="size-3" />
      {EXTRACTION_WORDS[status] ?? status}
    </span>
  );
}
