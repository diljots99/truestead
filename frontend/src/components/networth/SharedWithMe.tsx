import { Money } from "@/components/Money";
import { type SharedView, dateWords, rateWords } from "@/lib/networth";

/** Headline totals someone has chosen to share with you: totals only, never their accounts. */
export function SharedWithMe({ views }: { views: SharedView[] }) {
  if (views.length === 0) return null;
  return (
    <section aria-label="Shared with you" className="space-y-3">
      <h2 className="font-medium">Shared with you</h2>
      {views.map((v) => (
        <article
          key={v.grantor_name}
          className="space-y-1 rounded-card border border-line-subtle bg-surface p-4 text-sm"
        >
          <h3 className="font-medium">{v.grantor_name}</h3>
          <p className="text-fg-secondary">As of {dateWords(v.as_of)}</p>
          <p>
            Net worth: <Money value={v.net_worth} />
          </p>
          <p>
            Owns <Money value={v.assets} />, owes <Money value={v.liabilities} />
          </p>
          <p>
            Saved this month: <Money value={v.net_savings} />, rate {rateWords(v.savings_rate)}
          </p>
        </article>
      ))}
    </section>
  );
}
