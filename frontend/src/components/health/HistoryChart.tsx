import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { type History, bandLabel, dateWords } from "@/lib/health";

const WIDTH = 640;
const HEIGHT = 200;

/** The score at each month-end as one line on one 0 to 100 axis. A month with no score is a gap,
 * never a zero. The same numbers are always available as a table. */
export function HistoryChart({
  history,
  loading = false,
  table = true,
}: {
  history: History | null;
  loading?: boolean;
  /** Off when the page already lists the same months in a table. */
  table?: boolean;
}) {
  if (loading) return <Skeleton label="Loading the history" rows={3} />;
  if (history === null) {
    return (
      <Alert tone="danger" title="Couldn't load the history">
        Try again in a moment.
      </Alert>
    );
  }
  const items = [...history.items].sort((a, b) => a.month_end.localeCompare(b.month_end));
  if (items.length === 0) return <p className="text-sm text-fg-secondary">No month-end scores yet.</p>;
  const step = items.length > 1 ? WIDTH / (items.length - 1) : 0;
  const plotted = items.map((it, i) => ({
    it,
    x: i * step,
    y: it.score_display === null ? null : HEIGHT - (it.score_display / 100) * HEIGHT,
  }));
  const runs: (typeof plotted)[] = [];
  for (const p of plotted) {
    if (p.y === null) runs.push([]);
    else if (runs.length === 0 || plotted[plotted.indexOf(p) - 1]?.y === null) runs.push([p]);
    else runs[runs.length - 1].push(p);
  }
  return (
    <figure className="space-y-3">
      <figcaption className="text-sm font-medium text-fg-secondary">
        Score at each month-end (0 to 100)
      </figcaption>
      <svg
        viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
        role="img"
        aria-label="Score at each month-end"
        className="w-full"
      >
        <line x1="0" y1={HEIGHT - 1} x2={WIDTH} y2={HEIGHT - 1} className="stroke-axis" />
        {runs.map((run) =>
          run.length > 1 ? (
            <polyline
              key={run[0].it.month_end}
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
              key={p.it.month_end}
              cx={p.x}
              cy={p.y}
              r={p.it.status === "partial" ? 5 : 3}
              strokeWidth="2"
              className={
                p.it.status === "partial" ? "fill-surface stroke-series-1" : "fill-series-1 stroke-series-1"
              }
            />
          ),
        )}
      </svg>
      {items.some((i) => i.status === "partial") ? (
        <p className="text-sm text-fg-secondary">A hollow ring marks a month with only part of the data.</p>
      ) : null}
      {items.some((i) => i.facts_changed) ? (
        <p className="text-sm text-fg-secondary">
          Some recorded facts changed after a month ended. The stored score is kept.
        </p>
      ) : null}
      {table ? (
      <details>
        <summary className="cursor-pointer text-sm">View as table</summary>
        <table className="mt-2 w-full text-left text-sm">
          <caption className="sr-only">Score at each month-end</caption>
          <thead>
            <tr>
              <th scope="col">Month end</th>
              <th scope="col">Score</th>
              <th scope="col">Band</th>
              <th scope="col">Note</th>
            </tr>
          </thead>
          <tbody>
            {items.map((i) => (
              <tr key={i.month_end}>
                <th scope="row">{dateWords(i.month_end)}</th>
                <td>{i.score_display === null ? "No score" : i.score_display}</td>
                <td>{bandLabel(i.score_display)}</td>
                <td>
                  {i.status === "partial" ? "Part of the data" : i.facts_changed ? "Facts changed since" : ""}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
      ) : null}
    </figure>
  );
}
