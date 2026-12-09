"use client";

import { Check } from "lucide-react";
import { Checkbox as RadixCheckbox, RadioGroup as RadixRadioGroup, Switch as RadixSwitch } from "radix-ui";
import { type ReactNode, useId } from "react";

import { cn } from "@/lib/cn";

const BOX =
  "flex size-5 shrink-0 items-center justify-center rounded-tag border border-line-input bg-surface data-[state=checked]:border-action-primary data-[state=checked]:bg-action-primary data-[state=checked]:text-fg-on-primary disabled:cursor-not-allowed disabled:opacity-50";

/** Checkbox with a visible label. Use for independent yes/no choices. */
export function Checkbox({
  label,
  hint,
  ...props
}: Omit<RadixCheckbox.CheckboxProps, "id"> & { label: ReactNode; hint?: string }) {
  const id = useId();
  return (
    <div className="flex items-start gap-3">
      <RadixCheckbox.Root id={id} aria-describedby={hint ? `${id}-hint` : undefined} className={BOX} {...props}>
        <RadixCheckbox.Indicator>
          <Check aria-hidden="true" className="size-4" />
        </RadixCheckbox.Indicator>
      </RadixCheckbox.Root>
      <div>
        <label htmlFor={id} className="text-sm text-fg-primary">
          {label}
        </label>
        {hint ? (
          <p id={`${id}-hint`} className="text-sm text-fg-secondary">
            {hint}
          </p>
        ) : null}
      </div>
    </div>
  );
}

export interface RadioOption {
  value: string;
  label: string;
  disabled?: boolean;
}

/** Radio group for one choice from a few options; arrow keys move the selection. */
export function RadioGroup({
  legend,
  options,
  ...props
}: RadixRadioGroup.RadioGroupProps & { legend: string; options: RadioOption[] }) {
  const id = useId();
  return (
    <div role="group" aria-labelledby={`${id}-legend`} className="grid gap-2">
      <span id={`${id}-legend`} className="text-sm font-medium text-fg-primary">
        {legend}
      </span>
      <RadixRadioGroup.Root className="grid gap-2" aria-labelledby={`${id}-legend`} {...props}>
        {options.map((option) => (
          <div key={option.value} className="flex items-center gap-3">
            <RadixRadioGroup.Item
              id={`${id}-${option.value}`}
              value={option.value}
              disabled={option.disabled}
              className="flex size-5 items-center justify-center rounded-badge border border-line-input bg-surface data-[state=checked]:border-action-primary disabled:cursor-not-allowed disabled:opacity-50"
            >
              <RadixRadioGroup.Indicator className="size-2.5 rounded-badge bg-action-primary" />
            </RadixRadioGroup.Item>
            <label htmlFor={`${id}-${option.value}`} className="text-sm text-fg-primary">
              {option.label}
            </label>
          </div>
        ))}
      </RadixRadioGroup.Root>
    </div>
  );
}

/** Switch for settings that apply at once. The label says what is on, not "on/off". */
export function Switch({ label, ...props }: Omit<RadixSwitch.SwitchProps, "id"> & { label: string }) {
  const id = useId();
  return (
    <div className="flex items-center gap-3">
      <RadixSwitch.Root
        id={id}
        className={cn(
          "inline-flex h-6 w-11 shrink-0 items-center rounded-badge border border-line-input bg-surface-sunken p-0.5 data-[state=checked]:border-action-primary data-[state=checked]:bg-action-primary disabled:cursor-not-allowed disabled:opacity-50",
        )}
        {...props}
      >
        <RadixSwitch.Thumb className="block size-4 rounded-badge bg-surface shadow-card transition-transform data-[state=checked]:translate-x-5 motion-reduce:transition-none" />
      </RadixSwitch.Root>
      <label htmlFor={id} className="text-sm text-fg-primary">
        {label}
      </label>
    </div>
  );
}
