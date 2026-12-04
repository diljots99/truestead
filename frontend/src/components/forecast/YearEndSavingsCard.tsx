import { Money } from "@/components/Money";
import { RangeText } from "@/components/forecast/RangeText";
import { type YearEnd } from "@/lib/forecast";
import { dateWords } from "@/lib/networth";

/** Savings for the Indian financial year: what is saved so far plus what is expected to 31 March. */
export function YearEndSavingsCard({ year }: { year: YearEnd }) {
  return (
    <section
      aria-label="Savings this financial year"
      className="space-y-3 rounded-card border border-dashed border-line-default bg-surface-sunken p-4"
    >
      <h2 className="text-sm font-medium text-fg-secondary">
        Financial year {year.financial_year}, ending {dateWords(year.ends_on)}
      </h2>
      <dl className="grid gap-3 sm:grid-cols-3">
        <div>
          <dt className="text-sm text-fg-secondary">Saved so far (recorded)</dt>
          <dd className="font-serif text-xl font-semibold">
            <Money value={year.actual_to_date} />
          </dd>
        </div>
        <div>
          <dt className="text-sm text-fg-secondary">Expected until year end</dt>
          <dd className="font-serif text-xl font-semibold">
            <RangeText range={year.projected_remaining} />
          </dd>
        </div>
        <div>
          <dt className="text-sm text-fg-secondary">Expected for the year</dt>
          <dd className="font-serif text-xl font-semibold">
            <RangeText range={year.expected_total} />
          </dd>
        </div>
      </dl>
    </section>
  );
}
