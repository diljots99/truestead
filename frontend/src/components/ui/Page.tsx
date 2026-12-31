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
      <p className="text-2xl font-semibold tabular">{value}</p>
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

/** A row of headline figures (the prototype's `stats`): each tile has a title, a figure and one line of context. */
export function StatGrid({
  items,
}: {
  items: { title: string; value: ReactNode; note?: ReactNode; href?: string }[];
}) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      {items.map((i) => (
        <StatTile key={i.title} title={i.title} value={i.value} note={i.note} href={i.href} />
      ))}
    </div>
  );
}

/** Label and value pairs (the prototype's `kv`). */
export function KeyValue({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-1 gap-x-4 gap-y-1 text-sm sm:grid-cols-[max-content_1fr]">
      {rows.map(([k, v]) => (
        <div key={k} className="contents">
          <dt className="text-fg-secondary">{k}</dt>
          <dd className="min-w-0 break-words">{v}</dd>
        </div>
      ))}
    </dl>
  );
}

/** A card with its title and optional action buttons at the bottom. */
export function ProtoCard({
  title,
  children,
  actions,
}: {
  title: string;
  children: ReactNode;
  actions?: ReactNode;
}) {
  return (
    <SectionCard title={title}>
      {children}
      {actions ? <div className="flex flex-wrap gap-2">{actions}</div> : null}
    </SectionCard>
  );
}

/** Says plainly that a screen is laid out but a save is not wired to the backend yet. */
export function NotAvailableYet({ children }: { children?: ReactNode }) {
  return (
    <p role="note" className="rounded-card border border-info-border bg-info-bg p-3 text-sm text-info-fg">
      {children ?? "Saving is not available yet. This screen shows how it will work; nothing you enter here is stored."}
    </p>
  );
}

/** A link styled as a button, for screen actions that go somewhere. */
export function LinkButton({
  href,
  children,
  primary = false,
}: {
  href: string;
  children: ReactNode;
  primary?: boolean;
}) {
  return (
    <Link
      href={href}
      className={cn(
        "inline-flex min-h-10 items-center justify-center rounded-control border px-4 text-sm font-medium",
        primary
          ? "border-action-primary bg-action-primary text-fg-on-primary hover:bg-action-primary-hover"
          : "border-line-input bg-surface hover:bg-surface-sunken",
      )}
    >
      {children}
    </Link>
  );
}

/** The prototype's `simple` table: a visible caption, a shaded header row, right-aligned figures. */
export function ProtoTable({
  caption,
  columns,
  rows,
  empty = "Nothing here.",
}: {
  caption: string;
  columns: { h: string; num?: boolean }[];
  rows: ReactNode[][];
  empty?: string;
}) {
  if (rows.length === 0) return <p className="rounded-card border border-line-subtle bg-surface p-4 text-fg-secondary">{empty}</p>;
  return (
    <div className="overflow-x-auto rounded-card border border-line-subtle bg-surface">
      <table className="w-full border-collapse text-sm">
        <caption className="px-3 pb-1 pt-3 text-left text-fg-secondary">{caption}</caption>
        <thead className="bg-surface-sunken">
          <tr>
            {columns.map((c) => (
              <th key={c.h} scope="col" className={cn("px-3 py-2 font-semibold", c.num ? "text-right" : "text-left")}>
                {c.h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-t border-line-subtle">
              {r.map((cell, j) => (
                <td key={j} className={cn("px-3 py-2 align-middle", columns[j]?.num && "text-right tabular")}>
                  {cell}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Sections of one object as links (the prototype's `tabs` inside a page); the current one is marked for assistive tech. */
export function SubTabs({
  label,
  tabs,
  current,
}: {
  label: string;
  tabs: { id: string; label: string; href: string }[];
  current: string;
}) {
  return (
    <nav aria-label={label} className="flex flex-wrap gap-x-4 gap-y-1 border-b border-line-subtle">
      {tabs.map((t) => (
        <Link
          key={t.id}
          href={t.href}
          aria-current={t.id === current ? "page" : undefined}
          className={cn(
            "-mb-px inline-flex min-h-10 items-center border-b-2 px-1 text-sm",
            t.id === current ? "border-action-primary font-semibold" : "border-transparent text-fg-secondary hover:text-fg-link-hover",
          )}
        >
          {t.label}
        </Link>
      ))}
    </nav>
  );
}

/** A "← Back" style link above a page header. */
export function BackLink({ href, children }: { href: string; children: ReactNode }) {
  return (
    <p>
      <Link href={href} className="text-fg-link underline">
        {children}
      </Link>
    </p>
  );
}
