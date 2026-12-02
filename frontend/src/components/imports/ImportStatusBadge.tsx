import { CircleAlert, CircleCheck, Clock, Copy, Loader, Undo2, UserRound } from "lucide-react";

import { STATE_WORDS } from "@/lib/imports";

const ICONS = {
  received: Clock,
  reading: Loader,
  needs_review: UserRound,
  ready: CircleCheck,
  posting: Loader,
  posted: CircleCheck,
  duplicate: Copy,
  failed: CircleAlert,
  undone: Undo2,
} as const;

/** Import status as icon plus word, never colour alone (DESIGN_RULES §4). */
export function ImportStatusBadge({ state }: { state: string }) {
  const Icon = ICONS[state as keyof typeof ICONS] ?? Clock;
  return (
    <span className="inline-flex items-center gap-1 rounded-badge border border-line-subtle px-2 text-xs text-fg-secondary">
      <Icon aria-hidden="true" className="size-3" />
      {STATE_WORDS[state] ?? state}
    </span>
  );
}
