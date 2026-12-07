import { Money } from "@/components/Money";
import { LineWithSection } from "@/components/tax/LineWithSection";
import { type Computation, type Estimate, regimeWords } from "@/lib/tax";

function Column({ c, lower }: { c: Computation; lower: boolean }) {
  return (
    <section
      aria-label={`Under the ${regimeWords(c.regime)}`}
      className="space-y-3 rounded-card border border-line-subtle p-4"
    >
      <h2 className="font-medium capitalize">
        {regimeWords(c.regime)}
        {lower ? <span className="ml-2 text-sm font-normal text-fg-secondary">(lower tax)</span> : null}
      </h2>
      <p className="text-sm text-fg-secondary">Taxable income</p>
      <p className="text-xl">
        <Money value={c.taxable_income} />
      </p>
      <p className="text-sm text-fg-secondary">Tax for the year</p>
      <p className="text-2xl font-semibold">
        <Money value={c.total_tax} />
      </p>
      {c.heads.map((h) => (
        <div key={h.head}>
          <h3 className="mt-2 text-sm font-medium">{h.head.replaceAll("_", " ")}</h3>
          <ul>
            {h.lines.map((l) => (
              <LineWithSection key={l.id} line={l} />
            ))}
          </ul>
        </div>
      ))}
      {c.deductions.length > 0 ? (
        <div>
          <h3 className="mt-2 text-sm font-medium">Deductions</h3>
          <ul>
            {c.deductions.map((l) => (
              <LineWithSection key={l.id} line={l} />
            ))}
          </ul>
        </div>
      ) : null}
    </section>
  );
}

/** Both regimes side by side, with the lower one named in words. */
export function RegimeComparison({ estimate }: { estimate: Estimate }) {
  const lower = estimate.comparison.lower_regime;
  return (
    <div className="space-y-3">
      <p className="text-lg">
        The {regimeWords(lower)} comes out lower by <Money value={estimate.comparison.difference} />.
      </p>
      <div className="grid gap-4 md:grid-cols-2">
        <Column c={estimate.old} lower={lower === "old"} />
        <Column c={estimate.new} lower={lower === "new"} />
      </div>
      {estimate.paid_so_far ? (
        <p>
          Paid so far <Money value={estimate.paid_so_far} />;{" "}
          {estimate.expected_refund ? "a refund of " : "still to pay "}
          <Money value={estimate.remaining_or_refund} />.
        </p>
      ) : null}
    </div>
  );
}
