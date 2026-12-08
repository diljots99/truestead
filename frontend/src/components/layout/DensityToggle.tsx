"use client";

import { Rows3, Rows4 } from "lucide-react";

import { setDensity, useDensity } from "@/lib/density";

/** Switches between comfortable and compact rows. The label says what a press will do. */
export function DensityToggle() {
  const density = useDensity();
  const compact = density === "compact";
  return (
    <button
      type="button"
      onClick={() => setDensity(compact ? "comfortable" : "compact")}
      aria-label={compact ? "Switch to comfortable rows" : "Switch to compact rows"}
      className="inline-flex size-11 items-center justify-center rounded-control text-fg-secondary hover:bg-hover hover:text-fg-primary"
    >
      {compact ? <Rows3 aria-hidden="true" className="size-5" /> : <Rows4 aria-hidden="true" className="size-5" />}
    </button>
  );
}
