import Link from "next/link";

import { dateWords, type Freshness } from "@/lib/networth";

/** How current the picture is, and what needs attention to make it more complete. */
export function FreshnessLine({ freshness }: { freshness: Freshness }) {
  const stale = freshness.stale_accounts;
  return (
    <div className="space-y-2 text-sm">
      <p className="text-fg-secondary">
        {freshness.complete_to
          ? `Complete through ${dateWords(freshness.complete_to)}`
          : "No account has a checked statement yet"}
      </p>
      {stale.length > 0 || freshness.uncategorised_count > 0 ? (
        <section
          aria-label="Needs attention"
          className="space-y-1 rounded-card border border-line-subtle bg-surface p-4"
        >
          <h2 className="font-medium">Needs attention</h2>
          <ul className="space-y-1">
            {stale.map((s) => (
              <li key={s.account_id}>
                <Link className="text-fg-link underline hover:text-fg-link-hover" href={s.coverage_link}>
                  {s.label}
                </Link>{" "}
                <span className="text-fg-secondary">
                  {s.last_reconciled_through
                    ? `last checked to ${dateWords(s.last_reconciled_through)}`
                    : "no checked statement"}
                </span>
              </li>
            ))}
            {freshness.uncategorised_count > 0 ? (
              <li>
                {freshness.triage_link ? (
                  <Link
                    className="text-fg-link underline hover:text-fg-link-hover"
                    href={freshness.triage_link}
                  >
                    {freshness.uncategorised_count} uncategorised{" "}
                    {freshness.uncategorised_count === 1 ? "entry" : "entries"}
                  </Link>
                ) : (
                  `${freshness.uncategorised_count} uncategorised entries`
                )}
              </li>
            ) : null}
          </ul>
        </section>
      ) : null}
    </div>
  );
}
