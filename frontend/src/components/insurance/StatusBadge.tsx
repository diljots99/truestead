import { statusTone } from "@/lib/insurance";

const TONES = {
  success: "border-success-border bg-success-bg text-success-fg",
  warning: "border-warning-border bg-warning-bg text-warning-fg",
  danger: "border-danger-border bg-danger-bg text-danger-fg",
  info: "border-info-border bg-info-bg text-info-fg",
};

/** A status as words, with a tone. The word carries the meaning; the tone only helps. */
export function StatusBadge({ status, label }: { status: string; label: string }) {
  return (
    <span className={`inline-block rounded-control border px-2 py-0.5 text-sm ${TONES[statusTone(status)]}`}>
      {label}
    </span>
  );
}
