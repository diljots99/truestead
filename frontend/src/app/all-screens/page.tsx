import type { Metadata } from "next";
import Link from "next/link";

import { PLACES, SCREEN_MAP } from "@/lib/nav";

export const metadata: Metadata = { title: "All screens" };

/** Every screen of the app, grouped by its place in the new design. Dynamic routes are listed by pattern. */
export default function Page() {
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-2xl font-semibold">All screens</h1>
      {PLACES.map((place) => {
        const rows = SCREEN_MAP.filter((entry) => entry.place === place.id);
        if (rows.length === 0) return null;
        return (
          <section key={place.id} aria-labelledby={`all-${place.id}`}>
            <h2 id={`all-${place.id}`} className="mb-2 font-semibold">{place.label}</h2>
            <ul className="grid gap-1 sm:grid-cols-2">
              {rows.map((row) =>
                row.pattern.includes("[") ? (
                  <li key={row.pattern} className="text-sm text-fg-muted">{row.pattern}</li>
                ) : (
                  <li key={row.pattern}>
                    <Link href={row.pattern} className="text-sm text-action-primary underline">{row.pattern}</Link>
                  </li>
                ),
              )}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
