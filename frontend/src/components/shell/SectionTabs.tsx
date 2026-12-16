import Link from "next/link";

import type { Place } from "@/lib/nav";

/** Links between the screens of one place; the current one is marked for sighted and screen-reader users. */
export function SectionTabs({ place, activeId }: { place: Place; activeId?: string }) {
  return (
    <nav aria-label={`${place.label} sections`} className="border-b border-line-subtle bg-surface px-4 lg:px-8 print:hidden">
      {place.intro ? (
        <div className="pt-4">
          <p className="font-serif text-xl font-semibold">{place.label}</p>
          <p className="text-sm text-fg-secondary">{place.intro}</p>
        </div>
      ) : null}
      <ul className="flex gap-1 overflow-x-auto">
        {place.tabs.map((tab) => (
          <li key={tab.id}>
            <Link
              href={tab.href}
              aria-current={tab.id === activeId ? "page" : undefined}
              className="inline-flex min-h-10 items-center whitespace-nowrap border-b-2 border-transparent px-3 text-sm font-medium text-fg-secondary hover:text-fg-primary aria-[current=page]:border-action-primary aria-[current=page]:text-fg-primary"
            >
              {tab.label}
            </Link>
          </li>
        ))}
      </ul>
    </nav>
  );
}
