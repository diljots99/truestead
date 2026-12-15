/** Date range presets shared by every list (specs/026 FR-010). All dates are ISO `YYYY-MM-DD`. */

export type RangePreset = "all" | "this-month" | "last-month" | "this-quarter" | "this-fy" | "last-12-months" | "custom";

export const PRESET_LABELS: Record<RangePreset, string> = {
  all: "All dates",
  "this-month": "This month",
  "last-month": "Last month",
  "this-quarter": "This quarter",
  "this-fy": "This financial year",
  "last-12-months": "Last 12 months",
  custom: "Custom",
};

export interface DateRange {
  from: string;
  to: string;
}

const iso = (y: number, m: number, d: number) =>
  `${String(y).padStart(4, "0")}-${String(m).padStart(2, "0")}-${String(d).padStart(2, "0")}`;
const lastDay = (y: number, m: number) => new Date(Date.UTC(y, m, 0)).getUTCDate();

/** The range for a preset, from today's date. The financial year runs April to March (India). */
export function presetRange(preset: Exclude<RangePreset, "custom" | "all">, today: string): DateRange {
  const [y, m, d] = today.split("-").map(Number);
  switch (preset) {
    case "this-month":
      return { from: iso(y, m, 1), to: iso(y, m, lastDay(y, m)) };
    case "last-month": {
      const py = m === 1 ? y - 1 : y;
      const pm = m === 1 ? 12 : m - 1;
      return { from: iso(py, pm, 1), to: iso(py, pm, lastDay(py, pm)) };
    }
    case "this-quarter": {
      const start = m - ((m - 1) % 3);
      return { from: iso(y, start, 1), to: iso(y, start + 2, lastDay(y, start + 2)) };
    }
    case "this-fy": {
      const fy = m >= 4 ? y : y - 1;
      return { from: iso(fy, 4, 1), to: iso(fy + 1, 3, 31) };
    }
    case "last-12-months": {
      const from = new Date(Date.UTC(y - 1, m - 1, d + 1));
      return { from: iso(from.getUTCFullYear(), from.getUTCMonth() + 1, from.getUTCDate()), to: today };
    }
  }
}
