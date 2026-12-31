import { displayDate } from "@/lib/dates";
import { bureauLabel, chartPoints, type HistorySeries } from "@/lib/credit";

const WIDTH = 480;
const HEIGHT = 120;

/** One bureau's scores over time on that bureau's own scale, with a table underneath for screen readers. */
/** `hideTable` is for a screen that already lists every score in its own table. */
export function ScoreHistoryChart({ series, hideTable = false }: { series: HistorySeries; hideTable?: boolean }) {
  const points = chartPoints(series, WIDTH, HEIGHT);
  const name = bureauLabel(series.bureau);
  return (
    <section
      aria-label={`${name} score history`}
      className="rounded-card border border-line-subtle bg-surface p-4"
    >
      <h2 className="text-lg font-semibold">{name}</h2>
      <p className="text-sm text-fg-secondary">
        Scale {series.scale_min} to {series.scale_max}. Each bureau has its own scale and scores are not
        compared across bureaus.
      </p>
      {series.refresh_overdue ? <p className="text-sm text-warning-fg">A new report is due.</p> : null}
      {points.length > 0 ? (
        <svg
          role="img"
          aria-label={`${name} scores`}
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          className="mt-2 w-full"
        >
          <polyline
            fill="none"
            strokeWidth="2"
            className="stroke-series-1"
            points={points.map((p) => `${p.x},${p.y}`).join(" ")}
          />
          {points.map((p) => (
            <circle key={p.label} cx={p.x} cy={p.y} r="3" className="fill-series-1" />
          ))}
        </svg>
      ) : (
        <p className="mt-2 text-fg-secondary">No scored reports yet.</p>
      )}
      {hideTable ? null : (
        <table className="mt-2 w-full text-sm">
          <caption className="sr-only">{name} scores by report date</caption>
          <tbody>
            {series.points.map((p) => (
              <tr key={p.report_id}>
                <td>{displayDate(p.report_date)}</td>
                <td className="text-right">{p.score.value === null ? "No score yet" : p.score.value}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
