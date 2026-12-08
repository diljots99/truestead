import { Avatar as RadixAvatar } from "radix-ui";
import type { HTMLAttributes, ReactNode } from "react";

import { cn } from "@/lib/cn";

const BADGE_TONES = {
  neutral: "border-line-default bg-surface-sunken text-fg-secondary",
  success: "border-success-border bg-success-bg text-success-fg",
  warning: "border-warning-border bg-warning-bg text-warning-fg",
  danger: "border-danger-border bg-danger-bg text-danger-fg",
  info: "border-info-border bg-info-bg text-info-fg",
} as const;

/** Short status label. Always words (and optionally an icon), never colour alone. */
export function Badge({
  tone = "neutral",
  icon,
  children,
  className,
}: {
  tone?: keyof typeof BADGE_TONES;
  icon?: ReactNode;
  children: ReactNode;
  className?: string;
}) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 rounded-badge border px-2 py-0.5 text-xs font-medium",
        BADGE_TONES[tone],
        className,
      )}
    >
      {icon ? <span aria-hidden="true">{icon}</span> : null}
      {children}
    </span>
  );
}

/** Surface for one group of related content. */
export function Card({ className, ...props }: HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-card border border-line-subtle bg-surface p-4 shadow-card", className)} {...props} />;
}

function initials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join("");
}

/** Person avatar with an initials fallback. The name is the accessible label. */
export function Avatar({ name, src }: { name: string; src?: string }) {
  return (
    <RadixAvatar.Root
      role="img"
      aria-label={name}
      className="inline-flex size-8 items-center justify-center overflow-hidden rounded-badge bg-selected text-xs font-medium text-fg-link"
    >
      {src ? <RadixAvatar.Image src={src} alt="" className="size-full object-cover" /> : null}
      <RadixAvatar.Fallback aria-hidden="true">{initials(name)}</RadixAvatar.Fallback>
    </RadixAvatar.Root>
  );
}
