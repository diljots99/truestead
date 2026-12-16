import type { ReactNode } from "react";

import { DASHES, STROKES, SWATCHES } from "@/components/charts/scale";
import { cn } from "@/lib/cn";

/** A chart that keeps its readable size on a phone: it scrolls sideways inside its own region, which
 * the keyboard can reach, and the page itself never scrolls sideways. */
export function ChartScroll({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div
      role="region"
      tabIndex={0}
      aria-label={`${label} chart, scrolls sideways on small screens`}
      className="overflow-x-auto focus-visible:outline-2 focus-visible:outline-line-focus"
    >
      {children}
    </div>
  );
}

/** The key: each series by its line or swatch and its name. */
export function ChartKey({ items, line = false }: { items: string[]; line?: boolean }) {
  return (
    <ul aria-label="Chart key" className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
      {items.map((name, i) => (
        <li key={name} className="flex items-center gap-2">
          {line ? (
            <svg width="26" height="10" aria-hidden="true">
              <line x1="1" x2="25" y1="5" y2="5" strokeWidth="2" strokeDasharray={DASHES[i]} className={STROKES[i]} />
            </svg>
          ) : (
            <span aria-hidden="true" className={cn("inline-block size-3 rounded-sm", SWATCHES[i])} />
          )}
          {name}
        </li>
      ))}
    </ul>
  );
}

/** Every chart's table view. */
export function Numbers({ children }: { children: ReactNode }) {
  return (
    <details>
      <summary className="cursor-pointer text-sm">Show the numbers</summary>
      <div className="mt-2">{children}</div>
    </details>
  );
}
