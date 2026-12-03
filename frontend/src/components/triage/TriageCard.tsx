"use client";

import { Lock, Sparkles } from "lucide-react";
import { type KeyboardEvent, useId, useState } from "react";

import { Money } from "@/components/Money";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { displayDate } from "@/lib/dates";
import { type CategoryChoice, type TriageItem, confidenceWords, inr } from "@/lib/f05";

export type TriageAction = "accept" | "set" | "skip" | "transfer" | "split" | "undo";

/**
 * One line to decide (design-system/components.md "TriageCard"). Enter accepts the suggestion,
 * typing filters the categories, S skips, T hands to transfer matching, K splits, Z undoes the last
 * decision. Shortcuts work on the card itself, never while typing in the search box.
 */
export function TriageCard({
  item,
  categories,
  busy = false,
  error = null,
  canUndo = false,
  onDecide,
}: {
  item: TriageItem;
  categories: CategoryChoice[];
  busy?: boolean;
  error?: string | null;
  canUndo?: boolean;
  onDecide: (action: TriageAction, categoryId?: string) => void;
}) {
  const [query, setQuery] = useState("");
  const headingId = useId();
  const suggested = item.suggestion?.category_id
    ? (categories.find((c) => c.category_id === item.suggestion?.category_id) ?? null)
    : null;
  const matches = query
    ? categories.filter((c) => c.name.toLowerCase().includes(query.toLowerCase())).slice(0, 8)
    : [];
  const disabled = busy || item.locked;
  const money = inr(item.amount);

  function onKeyDown(event: KeyboardEvent<HTMLElement>) {
    if (event.target !== event.currentTarget || disabled) return;
    const key = event.key.toLowerCase();
    if (event.key === "Enter" && item.suggestion) onDecide("accept");
    else if (key === "s") onDecide("skip");
    else if (key === "t") onDecide("transfer");
    else if (key === "k") onDecide("split");
    else if (key === "z" && canUndo) onDecide("undo");
    else return;
    event.preventDefault();
  }

  return (
    <section
      role="region"
      aria-labelledby={headingId}
      tabIndex={0}
      onKeyDown={onKeyDown}
      aria-busy={busy || undefined}
      className="space-y-3 rounded-card border border-line-subtle bg-surface p-4"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h2 id={headingId} className="font-medium">
          {item.description}
        </h2>
        <Money value={money} flow={item.side === "C" ? "in" : "out"} />
      </div>
      <p className="text-sm text-fg-secondary">
        {displayDate(item.date)}
        {item.payee ? ` · ${item.payee.name}` : ""}
      </p>
      {item.locked ? (
        <p className="flex items-center gap-2 text-sm text-fg-secondary">
          <Lock aria-hidden="true" className="size-4" />
          This month is locked.
        </p>
      ) : null}
      {item.suggestion ? (
        <p className="flex items-center gap-2 text-sm">
          <Sparkles aria-hidden="true" className="size-4" />
          <span>
            Suggested: {suggested?.name ?? "a split"} · {confidenceWords(item.suggestion.confidence)} (
            {item.suggestion.confidence}) · {item.suggestion.reason}
          </span>
        </p>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        {item.choices.map((c) => (
          <button
            key={c.category_id}
            type="button"
            disabled={disabled}
            onClick={() => onDecide("set", c.category_id)}
            className={BUTTON_SECONDARY}
          >
            {c.name}
          </button>
        ))}
      </div>
      <div className="space-y-1">
        <label htmlFor={`${headingId}-search`} className="block text-sm font-medium">
          Find a category
        </label>
        <input
          id={`${headingId}-search`}
          role="combobox"
          aria-expanded={matches.length > 0}
          aria-controls={`${headingId}-list`}
          value={query}
          disabled={disabled}
          onChange={(e) => setQuery(e.target.value)}
          className={FIELD}
        />
        {matches.length > 0 ? (
          <ul id={`${headingId}-list`} role="listbox" className="rounded-control border border-line-subtle">
            {matches.map((c) => (
              <li key={c.category_id} role="option" aria-selected={false}>
                <button
                  type="button"
                  className="min-h-10 w-full px-3 text-left hover:bg-hover"
                  onClick={() => {
                    setQuery("");
                    onDecide("set", c.category_id);
                  }}
                >
                  {c.name}
                </button>
              </li>
            ))}
          </ul>
        ) : null}
      </div>
      <div className="flex flex-wrap gap-2">
        {item.suggestion ? (
          <button type="button" disabled={disabled} onClick={() => onDecide("accept")} className={BUTTON_PRIMARY}>
            Accept suggestion
          </button>
        ) : null}
        <button type="button" disabled={disabled} onClick={() => onDecide("skip")} className={BUTTON_SECONDARY}>
          Skip
        </button>
        <button type="button" disabled={disabled} onClick={() => onDecide("split")} className={BUTTON_SECONDARY}>
          Split
        </button>
        <button type="button" disabled={disabled} onClick={() => onDecide("transfer")} className={BUTTON_SECONDARY}>
          This is a transfer
        </button>
        {canUndo ? (
          <button type="button" onClick={() => onDecide("undo")} className={BUTTON_SECONDARY}>
            Undo last
          </button>
        ) : null}
      </div>
      <p className="text-xs text-fg-muted">Keys: Enter accepts, S skips, T transfer, K split, Z undoes.</p>
    </section>
  );
}
