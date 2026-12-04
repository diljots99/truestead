"use client";

import { type ReactNode, useState } from "react";

export interface Tab {
  id: string;
  label: string;
  panel: ReactNode;
}

/** Summary, Lots, Transactions and Documents for one holding. Left and right arrows move between them. */
export function HoldingTabs({ tabs }: { tabs: Tab[] }) {
  const [active, setActive] = useState(0);
  function onKey(event: React.KeyboardEvent, index: number) {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    if (step === 0) return;
    event.preventDefault();
    const next = (index + step + tabs.length) % tabs.length;
    setActive(next);
    document.getElementById(`tab-${tabs[next].id}`)?.focus();
  }
  return (
    <div className="space-y-4">
      <div role="tablist" aria-label="Holding sections" className="flex gap-2 border-b border-line-subtle">
        {tabs.map((tab, i) => (
          <button
            key={tab.id}
            id={`tab-${tab.id}`}
            type="button"
            role="tab"
            aria-selected={i === active}
            aria-controls={`panel-${tab.id}`}
            tabIndex={i === active ? 0 : -1}
            className={`px-3 py-2 ${i === active ? "border-b-2 border-accent font-semibold" : ""}`}
            onClick={() => setActive(i)}
            onKeyDown={(e) => onKey(e, i)}
          >
            {tab.label}
          </button>
        ))}
      </div>
      {tabs.map((tab, i) => (
        <div key={tab.id} id={`panel-${tab.id}`} role="tabpanel" aria-labelledby={`tab-${tab.id}`} hidden={i !== active}>
          {tab.panel}
        </div>
      ))}
    </div>
  );
}
