"use client";

import { type KeyboardEvent, type ReactNode, useRef, useState } from "react";

export interface TabSpec {
  id: string;
  label: string;
  count?: number;
}

/**
 * Tabs for views of one object (design-system/components.md "Tabs"): arrow keys move between tabs,
 * Home and End jump, and the selected tab is the one in the tab order.
 */
export function Tabs({
  label,
  tabs,
  panels,
  render,
}: {
  label: string;
  tabs: TabSpec[];
  /**
   * The panel for each tab id. Server pages must use this: a `render` function cannot be passed from a
   * Server Component to this Client Component.
   */
  panels?: Record<string, ReactNode>;
  /** The panel for a tab id, for callers that are themselves Client Components. */
  render?: (id: string) => ReactNode;
}) {
  const [selected, setSelected] = useState(tabs[0].id);
  const refs = useRef<Record<string, HTMLButtonElement | null>>({});

  function move(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const last = tabs.length - 1;
    const next =
      event.key === "ArrowRight" ? (index === last ? 0 : index + 1)
      : event.key === "ArrowLeft" ? (index === 0 ? last : index - 1)
      : event.key === "Home" ? 0
      : event.key === "End" ? last
      : null;
    if (next === null) return;
    event.preventDefault();
    setSelected(tabs[next].id);
    refs.current[tabs[next].id]?.focus();
  }

  return (
    <div className="space-y-4">
      <div role="tablist" aria-label={label} className="flex flex-wrap gap-4 border-b border-line-subtle">
        {tabs.map((tab, index) => {
          const active = tab.id === selected;
          return (
            <button
              key={tab.id}
              ref={(node) => {
                refs.current[tab.id] = node;
              }}
              id={`tab-${tab.id}`}
              role="tab"
              type="button"
              aria-selected={active}
              aria-controls={`panel-${tab.id}`}
              tabIndex={active ? 0 : -1}
              onClick={() => setSelected(tab.id)}
              onKeyDown={(event) => move(event, index)}
              className={`-mb-px min-h-10 border-b-2 px-1 text-sm font-medium ${
                active ? "border-action-primary text-fg-primary" : "border-transparent text-fg-secondary hover:text-fg-primary"
              }`}
            >
              {tab.label}
              {tab.count ? <span className="ml-1 text-fg-muted">({tab.count})</span> : null}
            </button>
          );
        })}
      </div>
      <div role="tabpanel" id={`panel-${selected}`} aria-labelledby={`tab-${selected}`}>
        {panels ? panels[selected] : render?.(selected)}
      </div>
    </div>
  );
}
