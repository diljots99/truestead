"use client";

import { ChevronDown } from "lucide-react";
import { forwardRef, type SelectHTMLAttributes, useId } from "react";

import { cn } from "@/lib/cn";

import { FIELD } from "./field";

export interface SelectOption {
  value: string;
  label: string;
}

export interface SelectProps extends Omit<SelectHTMLAttributes<HTMLSelectElement>, "id"> {
  id?: string;
  label: string;
  options: SelectOption[];
  error?: string;
}

/** Labelled native select: best keyboard and screen-reader behaviour for a short list. */
export const Select = forwardRef<HTMLSelectElement, SelectProps>(function Select(
  { id, label, options, error, className, ...rest },
  ref,
) {
  const generated = useId();
  const base = id ?? generated;
  return (
    <div className="grid gap-1">
      <label htmlFor={base} className="text-sm font-medium text-fg-primary">
        {label}
      </label>
      <div className="relative">
        <select
          ref={ref}
          id={base}
          aria-invalid={error ? true : undefined}
          aria-describedby={error ? `${base}-error` : undefined}
          className={cn(FIELD, "appearance-none pr-9 disabled:cursor-not-allowed disabled:opacity-50", error && "border-danger-icon", className)}
          {...rest}
        >
          {options.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
        <ChevronDown aria-hidden="true" className="pointer-events-none absolute right-3 top-1/2 size-4 -translate-y-1/2 text-fg-secondary" />
      </div>
      {error ? (
        <p id={`${base}-error`} className="text-sm text-danger-fg">
          {error}
        </p>
      ) : null}
    </div>
  );
});
