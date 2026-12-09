"use client";

import { type KeyboardEvent, useId, useMemo, useState } from "react";

import { cn } from "@/lib/cn";

import { FIELD } from "./field";

export interface ComboboxOption {
  value: string;
  label: string;
}

/**
 * Type-to-filter picker for long lists (categories, payees), after the ARIA 1.2 combobox pattern:
 * ArrowDown/ArrowUp move through matches, Enter picks, Escape closes. The list is a listbox.
 */
export function Combobox({
  label,
  options,
  value,
  onChange,
  emptyText = "Nothing matches. Try a different word.",
}: {
  label: string;
  options: ComboboxOption[];
  value: string | null;
  onChange: (value: string) => void;
  emptyText?: string;
}) {
  const id = useId();
  const selected = options.find((o) => o.value === value);
  const [query, setQuery] = useState<string | null>(null);
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const text = query ?? selected?.label ?? "";
  const matches = useMemo(
    () => options.filter((o) => o.label.toLowerCase().includes((query ?? "").toLowerCase())),
    [options, query],
  );

  function choose(option: ComboboxOption) {
    onChange(option.value);
    setQuery(null);
    setOpen(false);
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === "ArrowDown") {
      event.preventDefault();
      setOpen(true);
      setActive((a) => Math.min(a + 1, matches.length - 1));
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActive((a) => Math.max(a - 1, 0));
    } else if (event.key === "Enter" && open && matches[active]) {
      event.preventDefault();
      choose(matches[active]);
    } else if (event.key === "Escape") {
      setOpen(false);
      setQuery(null);
    }
  }

  return (
    <div className="relative grid gap-1">
      <label htmlFor={`${id}-input`} className="text-sm font-medium text-fg-primary">
        {label}
      </label>
      <input
        id={`${id}-input`}
        role="combobox"
        aria-expanded={open}
        aria-controls={`${id}-list`}
        aria-autocomplete="list"
        aria-activedescendant={open && matches[active] ? `${id}-opt-${active}` : undefined}
        autoComplete="off"
        value={text}
        className={FIELD}
        onChange={(event) => {
          setQuery(event.target.value);
          setActive(0);
          setOpen(true);
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => {
          setOpen(false);
          setQuery(null);
        }}
        onKeyDown={onKeyDown}
      />
      {open ? (
        <ul
          id={`${id}-list`}
          role="listbox"
          aria-label={label}
          className="absolute top-full z-50 mt-1 max-h-60 w-full overflow-auto rounded-card border border-line-subtle bg-surface-raised py-1 shadow-popover"
        >
          {matches.length === 0 ? (
            <li role="presentation" className="px-3 py-2 text-sm text-fg-secondary">
              {emptyText}
            </li>
          ) : (
            matches.map((option, index) => (
              <li
                key={option.value}
                id={`${id}-opt-${index}`}
                role="option"
                aria-selected={option.value === value}
                className={cn("cursor-pointer px-3 py-2 text-sm", index === active && "bg-hover")}
                onMouseDown={(event) => {
                  event.preventDefault();
                  choose(option);
                }}
              >
                {option.label}
              </li>
            ))
          )}
        </ul>
      ) : null}
    </div>
  );
}
