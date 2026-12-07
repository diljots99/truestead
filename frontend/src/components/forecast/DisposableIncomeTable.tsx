"use client";

import { useRouter } from "next/navigation";

import { Money } from "@/components/Money";
import { RangeText } from "@/components/forecast/RangeText";
import { type DisposableMonth } from "@/lib/forecast";
import { monthWords } from "@/lib/networth";

const VIEWS = [
  { value: "actual_month", label: "The month it is paid" },
  { value: "monthly_equivalent", label: "Spread over twelve months" },
];

/** What is left each month after what is already committed. A yearly premium can fall in the
 * month it is paid, or be spread, and the person chooses. */
export function DisposableIncomeTable({ months, view }: { months: DisposableMonth[]; view: string }) {
  const router = useRouter();
  return (
    <section className="space-y-4">
      <fieldset className="flex flex-wrap gap-4">
        <legend className="text-sm font-medium text-fg-secondary">Show yearly payments</legend>
        {VIEWS.map((v) => (
          <label key={v.value} className="flex items-center gap-2 text-sm">
            <input
              type="radio"
              name="view"
              value={v.value}
              checked={view === v.value}
              onChange={() => router.push(`/forecast/disposable-income?view=${v.value}`)}
            />
            {v.label}
          </label>
        ))}
      </fieldset>
      {months.length === 0 ? (
        <p className="text-sm text-fg-secondary">Nothing to show yet.</p>
      ) : (
        <ul className="space-y-3">
          {months.map((m) => (
            <li key={m.month} className="space-y-2 rounded-card border border-dashed border-line-default p-4">
              <h2 className="font-medium">{monthWords(m.month)}</h2>
              <dl className="grid gap-2 sm:grid-cols-3">
                <div>
                  <dt className="text-sm text-fg-secondary">Money in</dt>
                  <dd>
                    <RangeText range={m.income} estimate={false} />
                  </dd>
                </div>
                <div>
                  <dt className="text-sm text-fg-secondary">Already committed</dt>
                  <dd>
                    <Money value={m.committed.total} />
                  </dd>
                </div>
                <div>
                  <dt className="text-sm text-fg-secondary">Left to spend or save</dt>
                  <dd>
                    <RangeText range={m.disposable_income} />
                  </dd>
                </div>
              </dl>
              <ul className="text-sm text-fg-secondary">
                {m.committed.items.map((i) => (
                  <li key={`${i.source_ref}-${i.name}`}>
                    {i.name}: <Money value={i.amount} />
                  </li>
                ))}
              </ul>
              {m.planned_investing.length > 0 ? (
                <p className="text-sm text-fg-secondary">
                  Planned investing, not counted as committed:{" "}
                  {m.planned_investing.map((i) => i.name).join(", ")}
                </p>
              ) : null}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
