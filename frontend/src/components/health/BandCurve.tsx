import { type BandPoint, curvePoints, metricWords } from "@/lib/health";

/** The band curve for one component: measure across, score up, with the same points as a table. */
export function BandCurve({
  bands,
  metric,
  unit,
}: {
  bands: BandPoint[];
  metric: string | null;
  unit: string;
}) {
  return (
    <figure className="space-y-2">
      <figcaption className="text-sm font-medium text-fg-secondary">
        How the measure becomes a score{metric === null ? "" : `. You are at ${metricWords(metric, unit)}`}
      </figcaption>
      <svg viewBox="0 0 320 100" role="img" aria-label="Score by measure" className="w-full">
        <polyline
          fill="none"
          strokeWidth="2"
          className="stroke-series-1"
          points={curvePoints(bands, 320, 100)}
        />
      </svg>
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Score by measure</caption>
        <thead>
          <tr>
            <th scope="col">Measure at or above</th>
            <th scope="col">Score</th>
          </tr>
        </thead>
        <tbody>
          {bands.map((b) => (
            <tr key={b.threshold}>
              <th scope="row" className="font-normal">
                {metricWords(b.threshold, unit)}
              </th>
              <td>{b.score}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </figure>
  );
}
