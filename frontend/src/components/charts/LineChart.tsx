import { ChartScroll } from "@/components/charts/Parts";
import { DASHES, FILLS, STROKES, labelIndices, niceTicks, shortRupees } from "@/components/charts/scale";

const W = 720;
const H = 290;
const LEFT = 64;
const RIGHT = 16;
const TOP = 14;
const BOTTOM = 34;

export interface LineSeries {
  name: string;
  /** One value per point; null is unknown and leaves a gap, never a zero. */
  values: (number | null)[];
}

/** Up to three lines on one money axis (no second axis). `summary` is the text alternative. */
export function LineChart({
  label,
  summary,
  dates,
  series,
}: {
  label: string;
  summary: string;
  dates: string[];
  series: LineSeries[];
}) {
  const known = series.flatMap((s) => s.values).filter((v): v is number => v !== null);
  const ticks = niceTicks(Math.min(0, ...known), Math.max(0, ...known));
  const low = ticks[0];
  const span = ticks[ticks.length - 1] - low;
  const count = dates.length;
  const x = (i: number) => (count === 1 ? LEFT + (W - LEFT - RIGHT) / 2 : LEFT + ((W - LEFT - RIGHT) * i) / (count - 1));
  const y = (v: number) => TOP + (H - TOP - BOTTOM) * (1 - (v - low) / span);
  const path = (values: (number | null)[]) =>
    values
      .map((v, i) => (v === null ? "" : `${i === 0 || values[i - 1] === null ? "M" : "L"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`))
      .join(" ")
      .trim();
  return (
    <ChartScroll label={label}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={summary} className="w-full min-w-xl">
        {ticks.map((v) => (
          <g key={v}>
            <line x1={LEFT} x2={W - RIGHT} y1={y(v)} y2={y(v)} className="stroke-line-subtle" />
            <text x={LEFT - 8} y={y(v) + 4} textAnchor="end" className="fill-fg-secondary text-xs">
              {shortRupees(v)}
            </text>
          </g>
        ))}
        {labelIndices(count).map((i) => (
          <text
            key={i}
            x={x(i)}
            y={H - 10}
            textAnchor={count > 1 && i === 0 ? "start" : count > 1 && i === count - 1 ? "end" : "middle"}
            className="fill-fg-secondary text-xs"
          >
            {dates[i]}
          </text>
        ))}
        {series.map((s, k) => (
          <g key={s.name} data-series={s.name}>
            <path d={path(s.values)} fill="none" strokeWidth="2" strokeDasharray={DASHES[k]} className={STROKES[k]} />
            {s.values.map((v, i) =>
              v === null ? null : (
                <circle key={i} cx={x(i)} cy={y(v)} r="3" className={FILLS[k]}>
                  <title>{`${dates[i]}: ${s.name} ${shortRupees(v)}`}</title>
                </circle>
              ),
            )}
          </g>
        ))}
      </svg>
    </ChartScroll>
  );
}
