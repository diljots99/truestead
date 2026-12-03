import Link from "next/link";
import type { ReactNode } from "react";

import { Money } from "@/components/Money";
import { StatusMixBar } from "@/components/networth/StatusMixBar";
import type { ApiMoney } from "@/lib/format/money";
import type { StatusSplit } from "@/lib/networth";

interface Props {
  title: string;
  value: ApiMoney | null;
  split?: StatusSplit;
  /** Said under the figure, such as "Not counting 2 items". */
  note?: ReactNode;
  href?: string;
  linkLabel?: string;
  /** Marks the figure as a projection: it is never mixed with recorded money. */
  label?: string;
}

/** One headline figure with how sure we are of it (a "figure card"). */
export function FigureCard({ title, value, split, note, href, linkLabel = "See breakdown", label }: Props) {
  return (
    <section aria-label={title} className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
      <h2 className="text-sm font-medium text-fg-secondary">{title}</h2>
      {label ? <p className="text-xs font-medium text-fg-secondary">{label}</p> : null}
      <p className="font-serif text-3xl font-semibold">
        <Money value={value} />
      </p>
      {note ? <p className="text-sm text-fg-secondary">{note}</p> : null}
      {split ? <StatusMixBar split={split} /> : null}
      {href ? (
        <Link className="text-sm text-fg-link underline hover:text-fg-link-hover" href={href}>
          {linkLabel}
          <span className="sr-only"> for {title}</span>
        </Link>
      ) : null}
    </section>
  );
}
