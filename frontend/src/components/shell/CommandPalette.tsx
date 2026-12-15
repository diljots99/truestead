"use client";

import { useRouter } from "next/navigation";
import { useId, useMemo, useState } from "react";

import { Dialog } from "@/components/ui/Overlays";
import { PLACES } from "@/lib/nav";

interface Result {
  key: string;
  label: string;
  group: string;
  href: string;
}

const PAGES: readonly Result[] = PLACES.flatMap((place) => [
  { key: place.id, label: place.label, group: "Places", href: place.href },
  ...place.tabs.map((tab) => ({
    key: `${place.id}:${tab.id}`,
    label: `${tab.label} (${place.label})`,
    group: "Pages",
    href: tab.href,
  })),
]);

/** Find anything (Ctrl+K): pages by name, or the transactions that match what was typed. Keyboard only works. */
export function CommandPalette({ open, onOpenChange }: { open: boolean; onOpenChange: (open: boolean) => void }) {
  const router = useRouter();
  const listId = useId();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);

  const results = useMemo<Result[]>(() => {
    const q = query.trim().toLowerCase();
    const pages = q ? PAGES.filter((r) => r.label.toLowerCase().includes(q)) : PAGES.filter((r) => r.group === "Places");
    const search: Result[] = q
      ? [{ key: "search", label: `Find transactions matching "${query.trim()}"`, group: "Transactions", href: `/transactions?q=${encodeURIComponent(query.trim())}` }]
      : [];
    return [...pages.slice(0, 12), ...search];
  }, [query]);

  function go(result: Result | undefined) {
    if (!result) return;
    onOpenChange(false);
    setQuery("");
    setActive(0);
    router.push(result.href);
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange} title="Find anything" description="Type a page name, or words from a transaction.">
      <input
        autoFocus
        role="combobox"
        aria-expanded="true"
        aria-controls={listId}
        aria-activedescendant={results[active] ? `${listId}-${active}` : undefined}
        aria-label="Find anything"
        value={query}
        onChange={(event) => {
          setQuery(event.target.value);
          setActive(0);
        }}
        onKeyDown={(event) => {
          if (event.key === "ArrowDown") {
            event.preventDefault();
            setActive((i) => Math.min(i + 1, results.length - 1));
          } else if (event.key === "ArrowUp") {
            event.preventDefault();
            setActive((i) => Math.max(i - 1, 0));
          } else if (event.key === "Enter") {
            event.preventDefault();
            go(results[active]);
          }
        }}
        className="min-h-11 w-full rounded-control border border-line-input bg-surface px-3 text-sm"
      />
      <ul id={listId} role="listbox" aria-label="Results" className="mt-3 space-y-1">
        {results.map((result, index) => (
          <li
            key={result.key}
            id={`${listId}-${index}`}
            role="option"
            aria-selected={index === active}
            onMouseEnter={() => setActive(index)}
            onClick={() => go(result)}
            className="flex min-h-10 cursor-pointer items-center justify-between rounded-control px-2 text-sm aria-selected:bg-hover"
          >
            <span>{result.label}</span>
            <span className="text-xs text-fg-muted">{result.group}</span>
          </li>
        ))}
        {results.length === 0 ? <li className="px-2 text-sm text-fg-muted">Nothing matches.</li> : null}
      </ul>
    </Dialog>
  );
}
