import { PLACES } from "./places";
import { SCREEN_MAP } from "./screenMap";
import type { Place, PlaceId, Tab } from "./types";

function toRegExp(pattern: string): RegExp {
  const source = pattern
    .split("/")
    .map((part) => (/^\[.+\]$/.test(part) ? "[^/]+" : part.replace(/[.*+?^${}()|\\]/g, "\\$&")))
    .join("/");
  return new RegExp(`^${source}$`);
}

const COMPILED = SCREEN_MAP.map((entry) => ({ entry, re: toRegExp(entry.pattern) }))
  // static routes first so `/accounts/new` wins over `/accounts/[id]`
  .sort((a, b) => Number(a.entry.pattern.includes("[")) - Number(b.entry.pattern.includes("[")));

export interface PlaceMatch {
  place: Place;
  tab: Tab | null;
}

export function placeById(id: PlaceId): Place | undefined {
  return PLACES.find((place) => place.id === id);
}

/** The place (and the best-fitting tab) a path belongs to, or null for an unknown path. */
export function matchPlace(pathname: string): PlaceMatch | null {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  if (path === "/soon/payments") return { place: placeById("payments")!, tab: null };
  const hit = COMPILED.find(({ re }) => re.test(path));
  const placeId = hit?.entry.place === "record" ? "transactions" : hit?.entry.place;
  const place = placeId ? placeById(placeId) : undefined;
  if (!place) return null;
  let tab: Tab | null = null;
  for (const t of place.tabs) {
    const isMatch = t.href === "/" ? path === "/" : path === t.href || path.startsWith(`${t.href}/`);
    if (isMatch && (!tab || t.href.length > tab.href.length)) tab = t;
  }
  return { place, tab };
}

/** The screen-map pattern a path belongs to (for example `/accounts/[id]`), or null. */
export function matchPattern(pathname: string): string | null {
  const path = pathname.length > 1 ? pathname.replace(/\/+$/, "") : pathname;
  return COMPILED.find(({ re }) => re.test(path))?.entry.pattern ?? null;
}
