"use client";

import { Loader2 } from "lucide-react";
import { type ButtonHTMLAttributes, forwardRef, type MouseEvent } from "react";

import { cn } from "@/lib/cn";

const VARIANTS = {
  primary: "bg-action-primary text-fg-on-primary hover:bg-action-primary-hover active:bg-action-primary-active",
  secondary: "border border-line-input bg-action-secondary text-fg-primary hover:bg-action-secondary-hover",
  danger: "bg-action-danger text-fg-on-danger hover:bg-action-danger-hover",
  ghost: "text-fg-link hover:bg-hover",
} as const;

const SIZES = { comfortable: "min-h-10 px-4", compact: "min-h-8 px-3" } as const;

export interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: keyof typeof VARIANTS;
  size?: keyof typeof SIZES;
  /** Shows a spinner and ignores clicks, so a slow request cannot be sent twice. Focus is kept. */
  loading?: boolean;
}

/** Verb-labelled action button with every state: hover, focus-visible, active, disabled, loading. */
export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "primary", size = "comfortable", loading = false, className, children, onClick, type = "button", ...rest },
  ref,
) {
  function handleClick(event: MouseEvent<HTMLButtonElement>) {
    if (loading) {
      event.preventDefault();
      return;
    }
    onClick?.(event);
  }
  return (
    <button
      ref={ref}
      type={type}
      aria-busy={loading || undefined}
      aria-disabled={loading || undefined}
      onClick={handleClick}
      className={cn(
        "inline-flex items-center justify-center gap-2 rounded-control text-sm font-medium disabled:cursor-not-allowed disabled:opacity-50",
        VARIANTS[variant],
        SIZES[size],
        loading && "cursor-progress",
        className,
      )}
      {...rest}
    >
      {loading ? <Loader2 aria-hidden="true" className="size-4 animate-spin motion-reduce:animate-none" /> : null}
      {children}
    </button>
  );
});

export interface IconButtonProps extends Omit<ButtonProps, "children"> {
  /** Required: an icon alone has no name for screen readers. */
  label: string;
  icon: React.ReactNode;
}

/** Icon-only button. The label is the accessible name and the tooltip text. */
export const IconButton = forwardRef<HTMLButtonElement, IconButtonProps>(function IconButton(
  { label, icon, className, variant = "ghost", ...rest },
  ref,
) {
  return (
    <Button
      ref={ref}
      variant={variant}
      aria-label={label}
      title={label}
      className={cn("size-10 min-h-10 px-0", className)}
      {...rest}
    >
      <span aria-hidden="true" className="inline-flex">
        {icon}
      </span>
    </Button>
  );
});
