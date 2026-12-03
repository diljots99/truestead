import Link from "next/link";

import { reasonWords, type UnknownItem } from "@/lib/networth";

/** What is not counted yet, and why, each with a way to fix it. Never shown as zero. */
export function UnknownPanel({ items }: { items: UnknownItem[] }) {
  return (
    <section
      aria-label="Not counted yet"
      className="space-y-2 rounded-card border border-line-subtle bg-surface p-4"
    >
      <h2 className="text-sm font-medium text-fg-secondary">Not counted yet</h2>
      {items.length === 0 ? (
        <p className="text-sm">Everything you have recorded is counted.</p>
      ) : (
        <ul className="space-y-2 text-sm">
          {items.map((u) => (
            <li key={`${u.source}-${u.item_id}`}>
              <span className="font-medium">{u.label}</span>
              <span className="block text-fg-secondary">{reasonWords(u.reason.code, u.reason.message)}</span>
              {u.reason.fix_link ? (
                <Link className="text-fg-link underline hover:text-fg-link-hover" href={u.reason.fix_link}>
                  Fix this<span className="sr-only">: {u.label}</span>
                </Link>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
