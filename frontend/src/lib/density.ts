"use client";

import { useSyncExternalStore } from "react";

export type Density = "comfortable" | "compact";

const EVENT = "ts-density-change";
const KEY = "ts-density";

function subscribe(onChange: () => void): () => void {
  window.addEventListener(EVENT, onChange);
  return () => window.removeEventListener(EVENT, onChange);
}

/** The density the page is showing; `data-density` on <html> is set before first paint by the inline script. */
export function currentDensity(): Density {
  return document.documentElement.dataset.density === "compact" ? "compact" : "comfortable";
}

/** Switches density for the whole page and remembers the choice on this device. */
export function setDensity(next: Density): void {
  document.documentElement.dataset.density = next;
  try {
    localStorage.setItem(KEY, next);
  } catch {
    /* storage can be unavailable (private mode); the choice still applies to this page */
  }
  window.dispatchEvent(new Event(EVENT));
}

/** Reactive density: rows are 48 px comfortable or 36 px compact (design-system/components.md "Table"). */
export function useDensity(): Density {
  return useSyncExternalStore(subscribe, currentDensity, () => "comfortable");
}
