import { Money } from "@/components/Money";
import { type Accuracy, type AccuracyRecord, percentWords } from "@/lib/forecast";
import { dateWords } from "@/lib/networth";

/** How close past forecasts came to what happened. Below eight comparisons it says so instead. */
export function AccuracySummary({ summary, records }: { summary: Accuracy; records: AccuracyRecord[] }) {
  return (
    <section className="space-y-4">
      {summary.enough_history && summary.typical_error && summary.within_range_share ? (
        <dl className="grid gap-3 sm:grid-cols-3">
          <div>
            <dt className="text-sm text-fg-secondary">Typical miss</dt>
            <dd className="font-serif text-xl font-semibold">
              <Money value={summary.typical_error} />
            </dd>
          </div>
          <div>
            <dt className="text-sm text-fg-secondary">Landed inside the range</dt>
            <dd className="font-serif text-xl font-semibold">{percentWords(summary.within_range_share)}</dd>
          </div>
          <div>
            <dt className="text-sm text-fg-secondary">Comparisons so far</dt>
            <dd className="font-serif text-xl font-semibold">{summary.comparisons}</dd>
          </div>
        </dl>
      ) : (
        <p className="rounded-card border border-dashed border-line-default p-4 text-sm">
          {summary.message ?? "Not enough history yet"}. Figures appear after eight comparisons;{" "}
          {summary.comparisons} so far.
        </p>
      )}
      {records.length > 0 ? (
        <table className="w-full text-sm">
          <caption className="sr-only">Past forecasts and what happened</caption>
          <thead>
            <tr className="text-left text-fg-secondary">
              <th scope="col">Made on</th>
              <th scope="col">For</th>
              <th scope="col">Expected</th>
              <th scope="col">Actual</th>
              <th scope="col">Result</th>
            </tr>
          </thead>
          <tbody>
            {records.map((r) => (
              <tr key={r.id}>
                <th scope="row" className="font-normal">
                  {dateWords(r.made_on)}
                </th>
                <td>{dateWords(r.due_on)}</td>
                <td>
                  <Money value={r.projected.expected} />
                </td>
                <td>{r.actual ? <Money value={r.actual} /> : "Not yet"}</td>
                <td>
                  {r.status === "measured"
                    ? r.within_range
                      ? "Inside the range"
                      : "Outside the range"
                    : r.status === "pending"
                      ? "Waiting"
                      : `Could not be measured: ${r.reason ?? "no data"}`}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : null}
    </section>
  );
}
