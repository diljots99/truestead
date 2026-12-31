import Link from "next/link";
import type { ReactNode } from "react";

import { Money } from "@/components/Money";
import { StatusChip } from "@/components/ui/Page";
import { cn } from "@/lib/cn";
import type { ApiMoney } from "@/lib/format/money";

/** A link back to the list a detail page came from (new design). */
export function BackLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <p>
      <Link href={href} className="text-sm text-fg-link underline hover:text-fg-link-hover">
        ← {children}
      </Link>
    </p>
  );
}

/** The row of screen actions under the tabs (the prototype's header buttons). */
export function PlanToolbar({ children }: { children: ReactNode }) {
  return <div className="flex flex-wrap items-center gap-2">{children}</div>;
}

/** The prototype's "Estimate" badge: a figure that is worked out, not recorded. */
export function EstimateChip() {
  return <StatusChip tone="info">Estimate</StatusChip>;
}

/** A card heading with a status chip beside it. */
export function TitleWithChip({ title, chip }: { title: string; chip: ReactNode }) {
  return (
    <span className="inline-flex flex-wrap items-center gap-2">
      {title} {chip}
    </span>
  );
}

/** A thin progress bar with its words beside it (never colour alone). */
export function ProtoBar({
  percent,
  label,
  over = false,
}: {
  percent: number;
  label: string;
  over?: boolean;
}) {
  const width = Math.max(0, Math.min(100, percent));
  return (
    <div
      role="progressbar"
      aria-label={label}
      aria-valuemin={0}
      aria-valuemax={100}
      aria-valuenow={Math.round(width)}
      className="h-2 rounded-control bg-surface-sunken"
    >
      <div className={cn("h-2 rounded-control", over ? "bg-danger-fg" : "bg-action-primary")} style={{ width: `${width}%` }} />
    </div>
  );
}

/** Money or the word Unknown, as a table cell. */
export function Amt({ value }: { value: ApiMoney | null | undefined }) {
  return <Money value={value} />;
}
