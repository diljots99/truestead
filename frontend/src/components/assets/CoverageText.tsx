import { Clock, ShieldCheck, ShieldOff, ShieldQuestion } from "lucide-react";

import { COVERAGE_WORDS, type CoverageView } from "@/lib/assets";

const ICON = { covered: ShieldCheck, expiring: Clock, expired: ShieldOff, unknown: ShieldQuestion };

/** Warranty and cover status in words with an icon, never colour alone. */
export function CoverageText({ coverage }: { coverage: CoverageView }) {
  const Icon = ICON[coverage.status];
  return (
    <span className="inline-flex items-center gap-1">
      <Icon aria-hidden="true" className="size-4 shrink-0" />
      <span className="font-medium">{COVERAGE_WORDS[coverage.status]}</span>
      {coverage.status === "unknown" ? (
        <span className="text-sm text-fg-secondary">Add the warranty card to find out.</span>
      ) : (
        <span className="text-sm text-fg-secondary">{coverage.text}</span>
      )}
    </span>
  );
}
