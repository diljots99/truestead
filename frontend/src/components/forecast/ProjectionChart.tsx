"use client";

import Decimal from "decimal.js";
import { useState } from "react";

import { Money } from "@/components/Money";
import { type BalancePoint } from "@/lib/forecast";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { dateWords } from "@/lib/networth";

const WIDTH = 640;
const HEIGHT = 220;

interface Props {
  points: BalancePoint[];
  /** Dates a flag starts on, marked on the line. */
  flagDates?: string[];
  title?: string;
}

/** The household total over time: a dashed expected line, a shaded low-to-high band, a zero line,
 * and the same numbers as a table one button away. Plain SVG in token colours. */
export function ProjectionChart({ points, flagDates = [], title = "Money over the next year" }: Props) {
  const [table, setTable] = useState(false);
  if (points.length === 0) {
    return <p className="text-sm text-fg-secondary">There is nothing to chart yet.</p>;
  }
  const values = points.flatMap((p) => [
    new Decimal(p.balance.low.amount),
    new Decimal(p.balance.high.amount),
  ]);
  const lo = Decimal.min(0, ...values);
  const hi = Decimal.max(0, ...values);
  const span = hi.minus(lo).isZero() ? new Decimal(1) : hi.minus(lo);
  const x = (i: number) => (points.length === 1 ? 0 : (i / (points.length - 1)) * WIDTH);
  const y = (v: string) =>
    HEIGHT -
    new Decimal(v)
      .minus(lo)
      .div(span)
      .times(HEIGHT - 8)
      .toNumber() -
    4;
  const line = points.map((p, i) => `${x(i)},${y(p.balance.expected.amount)}`).join(" ");
  const band = [
    ...points.map((p, i) => `${x(i)},${y(p.balance.high.amount)}`),
    ...points.map(
      (p, i) => `${x(points.length - 1 - i)},${y(points[points.length - 1 - i].balance.low.amount)}`,
    ),
  ].join(" ");
  const zero = y("0");
  const first = points[0];
  const last = points[points.length - 1];
  return (
    <figure className="space-y-3">
      <figcaption className="flex items-center justify-between gap-3">
        <span className="text-sm font-medium text-fg-secondary">{title}</span>
        <button type="button" className={BUTTON_SECONDARY} onClick={() => setTable(!table)}>
          {table ? "Show the chart" : "Show as a table"}
        </button>
      </figcaption>
      {table ? (
        <table className="w-full text-sm">
          <caption className="sr-only">{title}</caption>
          <thead>
            <tr className="text-left text-fg-secondary">
              <th scope="col">Date</th>
              <th scope="col">Expected</th>
              <th scope="col">Lowest</th>
              <th scope="col">Highest</th>
            </tr>
          </thead>
          <tbody>
            {points.map((p) => (
              <tr key={p.date}>
                <th scope="row" className="font-normal">
                  {dateWords(p.date)}
                </th>
                <td>
                  <Money value={p.balance.expected} />
                </td>
                <td>
                  <Money value={p.balance.low} />
                </td>
                <td>
                  <Money value={p.balance.high} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <svg
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="img"
          aria-label={`${title}, from ${dateWords(first.date)} to ${dateWords(last.date)}. A projection.`}
          className="w-full"
        >
          <polygon points={band} className="fill-series-1 opacity-20" />
          <line x1="0" y1={zero} x2={WIDTH} y2={zero} className="stroke-axis" />
          <polyline
            fill="none"
            strokeWidth="2"
            strokeDasharray="6 4"
            className="stroke-series-1"
            points={line}
          />
          {flagDates.map((d) => {
            const i = points.findIndex((p) => p.date >= d);
            return i < 0 ? null : (
              <circle
                key={d}
                cx={x(i)}
                cy={y(points[i].balance.expected.amount)}
                r="5"
                className="fill-series-2"
              />
            );
          })}
        </svg>
      )}
      <p className="text-xs text-fg-secondary">
        Dashed line: expected. Shaded band: how far off it could be. Dots: where a shortfall starts.
      </p>
    </figure>
  );
}
