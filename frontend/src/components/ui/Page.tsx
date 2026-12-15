import Link from "next/link";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/Display";
import { cn } from "@/lib/cn";

/** Page title with one plain sentence under it and the page's main actions on the right (new design). */
export function PageHeader({
  title,
  description,
  actions,
}: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <header className="flex flex-wrap items-end justify-between gap-3">
      <div className="space-y-1">
        <h1 className="font-serif text-3xl font-semibold">{title}</h1>
        {description ? <p className="max-w-reading text-fg-secondary">{description}</p> : null}
      </div>
      {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
    </header>
  );
}

/** One titled group of related content. The title is the region's accessible name. */
export function SectionCard({
  title,
  children,
  className,
}: {
  title: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section aria-label={title} className={cn("space-y-3 rounded-card border border-line-subtle bg-surface p-4", className)}>
      <h2 className="text-base font-semibold">{title}</h2>
      {children}
    </section>
  );
}

/** A headline figure with a title, one line of context and a link to the detail. */
export function StatTile({
  title,
  value,
  note,
  href,
  linkLabel = "See breakdown",
}: {
  title: string;
  value: ReactNode;
  note?: ReactNode;
  href?: string;
  linkLabel?: string;
}) {
  return (
    <section aria-label={title} className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
      <h2 className="text-base font-semibold">{title}</h2>
      <p className="font-serif text-3xl font-semibold">{value}</p>
      {note ? <p className="text-sm text-fg-secondary">{note}</p> : null}
      {href ? (
        <Link className="text-sm text-fg-link underline hover:text-fg-link-hover" href={href}>
          {linkLabel}
          <span className="sr-only"> for {title}</span>
        </Link>
      ) : null}
    </section>
  );
}

/** A status in words (never colour alone). */
export function StatusChip({
  tone = "neutral",
  children,
}: {
  tone?: "neutral" | "success" | "warning" | "danger" | "info";
  children: ReactNode;
}) {
  return <Badge tone={tone}>{children}</Badge>;
}

export interface ActionRow {
  id: string;
  text: ReactNode;
  action: string;
  href: string;
}

/** A list of things waiting on you, each with one verb button; says so when nothing is waiting. */
export function ActionList({ rows, emptyText }: { rows: ActionRow[]; emptyText: string }) {
  if (rows.length === 0) return <StatusChip tone="success">{emptyText}</StatusChip>;
  return (
    <ul className="divide-y divide-line-subtle">
      {rows.map((row) => (
        <li key={row.id} className="flex items-center justify-between gap-3 py-2">
          <span>{row.text}</span>
          <Link
            href={row.href}
            className="inline-flex min-h-9 shrink-0 items-center rounded-control border border-line-input px-3 text-sm font-medium hover:bg-surface-sunken"
          >
            {row.action}
          </Link>
        </li>
      ))}
    </ul>
  );
}
