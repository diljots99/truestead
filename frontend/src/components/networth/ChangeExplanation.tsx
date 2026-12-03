import { Money } from "@/components/Money";
import { type Explanation, causeWords, dateWords } from "@/lib/networth";

/** Why net worth changed between two dates: saving, investment value, and everything else. The
 * parts add up to the change. */
export function ChangeExplanation({ explanation }: { explanation: Explanation }) {
  return (
    <section
      aria-label="Why it changed"
      className="space-y-2 rounded-card border border-line-subtle bg-surface p-4"
    >
      <h2 className="font-medium">
        Why net worth changed, {dateWords(explanation.period_start)} to {dateWords(explanation.period_end)}
      </h2>
      <p className="text-sm text-fg-secondary">
        From <Money value={explanation.opening_net_worth} /> to{" "}
        <Money value={explanation.closing_net_worth} />.
      </p>
      <ul className="space-y-1 text-sm">
        <li className="flex justify-between gap-2">
          <span>Saved</span>
          <Money value={explanation.net_savings} flow="in" />
        </li>
        <li className="flex justify-between gap-2">
          <span>Investments rose or fell in value</span>
          <Money value={explanation.investment_value_change} flow="in" />
        </li>
        {explanation.other_changes.map((c) => (
          <li key={c.cause} className="flex justify-between gap-2">
            <span>{causeWords(c.cause)}</span>
            <Money value={c.amount} flow="in" />
          </li>
        ))}
        <li className="flex justify-between gap-2 border-t border-line-subtle pt-1 font-medium">
          <span>Total change</span>
          <Money value={explanation.change} flow="in" />
        </li>
      </ul>
      {explanation.investment_flows_known ? null : (
        <p className="text-sm text-fg-secondary">
          Money put into or taken out of investments is not known yet, so part of the investment line may be
          your own contributions.
        </p>
      )}
    </section>
  );
}
