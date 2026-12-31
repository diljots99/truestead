/** Axis helpers for the small SVG charts. Positions are numbers (they are only pixels); the money
 * shown beside them is always formatted from the exact strings. */

const MINUS = "−";

/** About four evenly spaced round ticks covering `lo` to `hi`. */
export function niceTicks(lo: number, hi: number): number[] {
  // A flat range (everything zero) still needs two ticks, or the axis would have no height.
  if (hi === lo) hi = lo + 1;
  const raw = (hi - lo) / 4;
  const power = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map((m) => m * power).find((x) => x >= raw) as number;
  const first = Math.floor(lo / step) * step;
  const last = Math.ceil(hi / step) * step;
  const ticks: number[] = [];
  for (let v = first; v <= last + step / 2; v += step) ticks.push(v);
  return ticks;
}

/** A short rupee label for an axis: ₹12.5 L, ₹1.2 Cr, ₹40K. */
export function shortRupees(value: number): string {
  const abs = Math.abs(value);
  const trim = (n: number) => n.toFixed(1).replace(/\.0$/, "");
  const body =
    abs >= 1e7 ? `${trim(abs / 1e7)} Cr` : abs >= 1e5 ? `${trim(abs / 1e5)} L` : abs >= 1e3 ? `${(abs / 1e3).toFixed(0)}K` : abs.toFixed(0);
  return `${value < 0 ? MINUS : ""}₹${body}`;
}

/** Indices of up to five labels spread across `count` points. */
export function labelIndices(count: number): number[] {
  return [...new Set([0, 1, 2, 3, 4].map((i) => Math.round((i * (count - 1)) / 4)))].filter((i) => i >= 0);
}

/** Series styles in the fixed, validated order. Lines differ by dash as well as colour. */
export const STROKES = ["stroke-series-1", "stroke-series-2", "stroke-series-3", "stroke-series-4", "stroke-series-5"];
export const FILLS = ["fill-series-1", "fill-series-2", "fill-series-3", "fill-series-4", "fill-series-5"];
export const SWATCHES = ["bg-series-1", "bg-series-2", "bg-series-3", "bg-series-4", "bg-series-5"];
export const DASHES = [undefined, "8 4", "2 4"];
