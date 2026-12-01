import { AlertTriangle, CircleCheck, Info, OctagonAlert } from "lucide-react";
import type { ReactNode } from "react";

const TONES = {
  info: { icon: Info, cls: "bg-info-bg text-info-fg border-info-border" },
  success: { icon: CircleCheck, cls: "bg-success-bg text-success-fg border-success-border" },
  warning: { icon: AlertTriangle, cls: "bg-warning-bg text-warning-fg border-warning-border" },
  danger: { icon: OctagonAlert, cls: "bg-danger-bg text-danger-fg border-danger-border" },
} as const;

/** Inline, persistent message: icon + text, never colour alone (design-system/components.md "Alert"). */
export function Alert({
  tone,
  title,
  children,
  live = false,
}: {
  tone: keyof typeof TONES;
  title: string;
  children?: ReactNode;
  live?: boolean;
}) {
  const { icon: Icon, cls } = TONES[tone];
  return (
    <div role={live ? "alert" : undefined} className={`flex gap-3 rounded-control border p-3 text-sm ${cls}`}>
      <Icon aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <div>
        <p className="font-medium">{title}</p>
        {children ? <div className="mt-1">{children}</div> : null}
      </div>
    </div>
  );
}
