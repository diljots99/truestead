"use client";

import { type ReactNode } from "react";

import { type DateRange, PRESET_LABELS, presetRange, type RangePreset } from "@/lib/dateRanges";

import { Input } from "./Input";
import { Select } from "./Select";

export interface ListFilterValue {
  q: string;
  preset: RangePreset;
  range: DateRange | null;
}

/**
 * One filter pattern for list pages (specs/026 FR-010): a search box and a date range with presets.
 * Page-specific value filters go in `children`. Pass `ignoredBy` to say which cards or totals do not
 * follow the filter, so nobody reads a total as filtered when it is not.
 */
export function ListFilterBar({
  value,
  onChange,
  today,
  children,
  ignoredBy,
}: {
  value: ListFilterValue;
  onChange: (next: ListFilterValue) => void;
  today: string;
  children?: ReactNode;
  ignoredBy?: string;
}) {
  function setPreset(preset: RangePreset) {
    onChange({ ...value, preset, range: preset === "all" ? null : preset === "custom" ? (value.range ?? presetRange("this-month", today)) : presetRange(preset, today) });
  }
  return (
    <div role="search" className="grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
      <div className="flex flex-wrap items-end gap-3">
        <Input label="Search" type="search" value={value.q} onChange={(e) => onChange({ ...value, q: e.target.value })} />
        <Select
          label="Dates"
          value={value.preset}
          onChange={(e) => setPreset(e.target.value as RangePreset)}
          options={(Object.keys(PRESET_LABELS) as RangePreset[]).map((p) => ({ value: p, label: PRESET_LABELS[p] }))}
        />
        {value.preset === "custom" && value.range ? (
          <>
            <Input label="From" type="date" value={value.range.from} onChange={(e) => onChange({ ...value, range: { ...value.range!, from: e.target.value } })} />
            <Input label="To" type="date" value={value.range.to} onChange={(e) => onChange({ ...value, range: { ...value.range!, to: e.target.value } })} />
          </>
        ) : null}
        {children}
      </div>
      {ignoredBy ? <p className="text-xs text-fg-muted">{ignoredBy} do not follow these filters.</p> : null}
    </div>
  );
}
