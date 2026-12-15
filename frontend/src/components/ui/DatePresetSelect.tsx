"use client";

import { type DateRange, PRESET_LABELS, presetRange, type RangePreset } from "@/lib/dateRanges";

import { Select } from "./Select";

const CHOICES = (Object.keys(PRESET_LABELS) as RangePreset[]).filter((p) => p !== "custom" && p !== "all");

/** A "Quick dates" choice that fills a From and To pair with the shared presets (specs/026 FR-010). */
export function DatePresetSelect({ today, onPick }: { today: string; onPick: (range: DateRange) => void }) {
  return (
    <Select
      label="Quick dates"
      value=""
      onChange={(e) => {
        const preset = e.target.value as RangePreset;
        if (preset) onPick(presetRange(preset as Exclude<RangePreset, "custom" | "all">, today));
      }}
      options={[{ value: "", label: "Pick a range" }, ...CHOICES.map((p) => ({ value: p, label: PRESET_LABELS[p] }))]}
    />
  );
}
