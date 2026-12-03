import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { type History, dateWords, plot, runs } from "@/lib/networth";

const WIDTH = 640;
const HEIGHT = 200;

interface Props {
  history: History | null;
  loading?: boolean;
  title?: string;
}

/** Net worth over time as one line on one axis, drawn in plain SVG with token colours. A gap is a
 * gap (never zero), an incomplete point is marked with a ring and a note, and the same numbers
 * are always one click away as a table. */
export function TrendChart({ history, loading = false, title = "Net worth over time" }: Props) {
  if (loading) return <Skeleton label="Loading the chart" rows={3} />;
  if (history === null) {
    return (
      <Alert tone="danger" title="Couldn't load the history">
        Try again in a moment.
      </Alert>
    );
  }
  const points = history.points;
  if (points.every((p) => p.nothing_recorded)) {
    return (
      <section aria-label={title} className="space-y-2">
        <h2 className="text-sm font-medium text-fg-secondary">{title}</h2>
        <p className="text-sm text-fg-secondary">Nothing was recorded in this period yet.</p>
      </section>
    );
  }
  const plotted = plot(points, WIDTH, HEIGHT);
  const first = points[0];
  const last = points[points.length - 1];
  return (
    <figure className="space-y-3">
      <figcaption className="text-sm font-medium text-fg-secondary">{title}</figcaption>
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label={`${title}, from ${dateWords(first.period_end)} to ${dateWords(last.period_end)}`}
        className="w-full"
      >
        <line x1="0" y1={HEIGHT - 1} x2={WIDTH} y2={HEIGHT - 1} className="stroke-axis" />
        {runs(plotted).map((run) =>
          run.length > 1 ? (
            <polyline
              key={run[0].index}
              fill="none"
              strokeWidth="2"
              className="stroke-series-1"
              points={run.map((p) => `${p.x},${p.y}`).join(" ")}
            />
          ) : null,
        )}
        {plotted.map((p) =>
          p.y === null ? null : (
            <circle
              key={p.index}
              cx={p.x}
              cy={p.y}
              r={p.point.incomplete ? 5 : 3}
              data-incomplete={p.point.incomplete || undefined}
              strokeWidth="2"
              className={
                p.point.incomplete ? "fill-surface stroke-series-1" : "fill-series-1 stroke-series-1"
              }
            />
          ),
        )}
      </svg>
      <p className="flex flex-wrap gap-x-4 text-sm">
        <span>
          {dateWords(first.period_end)}: <Money value={first.net_worth} />
        </span>
        <span>
          {dateWords(last.period_end)}: <Money value={last.net_worth} />
        </span>
      </p>
      {points.some((p) => p.incomplete) ? (
        <p className="text-sm text-fg-secondary">
          A hollow ring marks a date where the picture is incomplete. Open the table to see why.
        </p>
      ) : null}
      <details>
        <summary className="cursor-pointer text-sm">View as table</summary>
        <table className="mt-2 w-full text-left text-sm">
          <caption className="sr-only">{title}</caption>
          <thead>
            <tr>
              <th scope="col">Date</th>
              <th scope="col">Owned</th>
              <th scope="col">Owed</th>
              <th scope="col">Net worth</th>
              <th scope="col">Note</th>
            </tr>
          </thead>
          <tbody>
            {points.map((p) => (
              <tr key={p.period_end}>
                <th scope="row">{dateWords(p.period_end)}</th>
                <td>{p.nothing_recorded ? "Nothing recorded" : <Money value={p.assets} />}</td>
                <td>{p.nothing_recorded ? "Nothing recorded" : <Money value={p.liabilities} />}</td>
                <td>{p.nothing_recorded ? "Nothing recorded" : <Money value={p.net_worth} />}</td>
                <td>
                  {p.incomplete_reason ?? ""}
                  {p.changed_since_viewed ? " Changed since you last looked." : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
    </figure>
  );
}
