import { ChartScroll } from "@/components/charts/Parts";
import { FILLS, SWATCHES, niceTicks, shortRupees } from "@/components/charts/scale";
import { cn } from "@/lib/cn";

const W = 720;
const H = 270;
const LEFT = 64;
const RIGHT = 16;
const TOP = 14;
const BOTTOM = 34;

/** Columns over time: side by side, or stacked. One money axis; `summary` is the text alternative. */
export function ColumnChart({
  label,
  summary,
  periods,
  series,
  stacked = false,
}: {
  label: string;
  summary: string;
  periods: string[];
  series: { name: string; values: number[] }[];
  stacked?: boolean;
}) {
  const totals = periods.map((_, i) =>
    stacked ? series.reduce((t, s) => t + s.values[i], 0) : Math.max(0, ...series.map((s) => s.values[i])),
  );
  const ticks = niceTicks(0, Math.max(1, ...totals));
  const top = ticks[ticks.length - 1];
  const y = (v: number) => TOP + (H - TOP - BOTTOM) * (1 - v / top);
  const group = (W - LEFT - RIGHT) / Math.max(1, periods.length);
  const width = stacked ? Math.min(46, group * 0.7) : Math.min(26, group / (series.length + 0.6));
  const every = Math.ceil(periods.length / 8);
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
        {periods.map((period, i) => {
          const centre = LEFT + group * i + group / 2;
          let below = 0;
          return (
            <g key={period}>
              {series.map((s, k) => {
                const value = s.values[i];
                const base = stacked ? below : 0;
                below += stacked ? value : 0;
                const left = stacked ? centre - width / 2 : centre - (series.length * width) / 2 + k * width;
                return value > 0 ? (
                  <rect key={s.name} x={left} y={y(base + value)} width={width - 1} height={y(base) - y(base + value)} className={FILLS[k]}>
                    <title>{`${period}, ${s.name}: ${shortRupees(value)}`}</title>
                  </rect>
                ) : null;
              })}
              {i % every === 0 ? (
                <text x={centre} y={H - 10} textAnchor="middle" className="fill-fg-secondary text-xs">
                  {period}
                </text>
              ) : null}
            </g>
          );
        })}
      </svg>
    </ChartScroll>
  );
}

/** Horizontal bars with the name and the exact figure beside each: no axis, no colour meaning. */
export function HBars({ label, rows }: { label: string; rows: { name: string; value: number; text: string }[] }) {
  const max = Math.max(1, ...rows.map((r) => r.value));
  return (
    <ul aria-label={label} className="space-y-2 text-sm">
      {rows.map((r) => (
        <li key={r.name} className="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-3 sm:grid-cols-[12rem_minmax(0,1fr)_auto]">
          <span className="truncate">{r.name}</span>
          <span aria-hidden="true" className="order-last col-span-2 h-3 rounded-control bg-surface-sunken sm:order-none sm:col-span-1">
            <span className="block h-3 rounded-control bg-series-1" style={{ width: `${Math.max(1, (r.value / max) * 100)}%` }} />
          </span>
          <span className="tabular">{r.text}</span>
        </li>
      ))}
    </ul>
  );
}

/** One bar cut into parts, with each part named under it. */
export function SplitBar({ label, parts }: { label: string; parts: { name: string; value: number; text: string }[] }) {
  const total = parts.reduce((t, p) => t + p.value, 0);
  const percent = (v: number) => (total > 0 ? Math.round((v / total) * 100) : 0);
  return (
    <div className="space-y-2">
      <div role="img" aria-label={`${label}: ${parts.map((p) => `${p.name} ${p.text}`).join(", ")}`} className="flex h-4 gap-px overflow-hidden rounded-control bg-surface-sunken">
        {parts.map((p, i) => (
          <span key={p.name} className={SWATCHES[i]} style={{ width: `${percent(p.value)}%` }} />
        ))}
      </div>
      <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
        {parts.map((p, i) => (
          <li key={p.name} className="flex items-center gap-2">
            <span aria-hidden="true" className={cn("inline-block size-3 rounded-sm", SWATCHES[i])} />
            {p.name}: {p.text} ({percent(p.value)}%)
          </li>
        ))}
      </ul>
    </div>
  );
}

/** A small share-of-total bar for a table cell, with the percentage written. */
export function ShareBar({ percent }: { percent: number }) {
  return (
    <span className="flex items-center gap-2">
      <span className="block h-2 w-24 rounded-control bg-surface-sunken" aria-hidden="true">
        <span className="block h-2 rounded-control bg-action-primary" style={{ width: `${Math.max(0, Math.min(100, percent))}%` }} />
      </span>
      {percent}%
    </span>
  );
}
