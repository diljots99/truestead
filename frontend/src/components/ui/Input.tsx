"use client";

import { forwardRef, type InputHTMLAttributes, type ReactNode, type TextareaHTMLAttributes, useId } from "react";

import { cn } from "@/lib/cn";

import { FIELD } from "./field";

interface FieldChrome {
  label: string;
  hint?: string;
  /** Plain-language error: what happened and what to do next. Shown after the user leaves the field. */
  error?: string;
}

function ids(base: string, { hint, error }: Pick<FieldChrome, "hint" | "error">) {
  const hintId = hint ? `${base}-hint` : undefined;
  const errorId = error ? `${base}-error` : undefined;
  return { hintId, errorId, describedBy: [hintId, errorId].filter(Boolean).join(" ") || undefined };
}

function Chrome({
  base,
  chrome,
  children,
  required,
}: {
  base: string;
  chrome: FieldChrome;
  children: ReactNode;
  required?: boolean;
}) {
  const { hintId, errorId } = ids(base, chrome);
  return (
    <div className="grid gap-1">
      <label htmlFor={base} className="text-sm font-medium text-fg-primary">
        {chrome.label}
        {required ? <span className="text-fg-secondary"> (required)</span> : null}
      </label>
      {chrome.hint ? (
        <p id={hintId} className="text-sm text-fg-secondary">
          {chrome.hint}
        </p>
      ) : null}
      {children}
      {chrome.error ? (
        <p id={errorId} className="text-sm text-danger-fg">
          {chrome.error}
        </p>
      ) : null}
    </div>
  );
}

export interface InputProps extends Omit<InputHTMLAttributes<HTMLInputElement>, "id">, FieldChrome {
  id?: string;
  /** Money entry: ₹ prefix, decimal keypad, right-aligned figures. The value stays a decimal string. */
  money?: boolean;
}

/** Labelled text input. The label is always visible (never a placeholder), hint and error are wired with aria-describedby. */
export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { id, label, hint, error, money = false, className, required, ...rest },
  ref,
) {
  const generated = useId();
  const base = id ?? generated;
  const { describedBy } = ids(base, { hint, error });
  const control = (
    <input
      ref={ref}
      id={base}
      required={required}
      aria-invalid={error ? true : undefined}
      aria-describedby={describedBy}
      inputMode={money ? "decimal" : rest.inputMode}
      className={cn(
        FIELD,
        "disabled:cursor-not-allowed disabled:opacity-50",
        error && "border-danger-icon",
        money && "tabular pl-7 text-right",
        className,
      )}
      {...rest}
    />
  );
  return (
    <Chrome base={base} chrome={{ label, hint, error }} required={required}>
      {money ? (
        <div className="relative">
          <span aria-hidden="true" className="pointer-events-none absolute inset-y-0 left-3 flex items-center text-fg-secondary">
            ₹
          </span>
          {control}
        </div>
      ) : (
        control
      )}
    </Chrome>
  );
});

export interface TextareaProps extends Omit<TextareaHTMLAttributes<HTMLTextAreaElement>, "id">, FieldChrome {
  id?: string;
}

/** Labelled multi-line input with the same hint and error wiring as Input. */
export const Textarea = forwardRef<HTMLTextAreaElement, TextareaProps>(function Textarea(
  { id, label, hint, error, className, required, ...rest },
  ref,
) {
  const generated = useId();
  const base = id ?? generated;
  const { describedBy } = ids(base, { hint, error });
  return (
    <Chrome base={base} chrome={{ label, hint, error }} required={required}>
      <textarea
        ref={ref}
        id={base}
        required={required}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={cn(FIELD, "min-h-24 py-2 disabled:cursor-not-allowed disabled:opacity-50", error && "border-danger-icon", className)}
        {...rest}
      />
    </Chrome>
  );
});
