import { CircleHelp, OctagonAlert } from "lucide-react";

export type UtilisationState = "within" | "over" | "unknown" | "loading" | "error";

interface Props {
  /** Percent as the API sends it ("45.00"); null when the limit is unknown. */
  percent: string | null;
  state: UtilisationState;
  /** The household's highlight threshold, in percent. */
  threshold: string;
  /** What the bar measures, for screen readers: the card's name. */
  label: string;
}

/**
 * How much of a card's limit is in use. An unknown limit is shown as Unknown, never as 0%. Over the
 * household's threshold it gets an icon and words as well as colour (Principle XII, R15).
 */
export function UtilisationBar({ percent, state, threshold, label }: Props) {
  if (state === "loading") {
    return (
      <div
        role="status"
        aria-label={`Loading ${label} utilisation`}
        className="h-3 w-full rounded-badge bg-surface-sunken"
      />
    );
  }
  if (state === "error") {
    return (
      <p className="text-sm text-danger-fg">
        Couldn&apos;t load how much of {label} is in use. Try again in a moment.
      </p>
    );
  }
  if (state === "unknown" || percent === null) {
    return (
      <p className="inline-flex items-center gap-1 text-sm text-money-unknown">
        <CircleHelp aria-hidden="true" className="size-4" />
        Unknown: the limit of {label} isn&apos;t recorded, so it is left out of your overall figure.
      </p>
    );
  }
  const shown = Math.min(Number(percent), 100);
  const over = state === "over";
  return (
    <div className="space-y-1">
      <div
        role="progressbar"
        aria-label={`${label} utilisation`}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={shown}
        aria-valuetext={`${percent} percent of the limit in use`}
        className="h-3 w-full overflow-hidden rounded-badge bg-surface-sunken"
      >
        <div
          className={`h-full ${over ? "bg-warning-icon" : "bg-series-1"}`}
          style={{ width: `${shown}%` }}
        />
      </div>
      <p className="flex items-center gap-1 text-sm">
        {over ? <OctagonAlert aria-hidden="true" className="size-4 text-warning-icon" /> : null}
        <span className="tabular">{percent}% in use</span>
        {over ? <span className="text-warning-fg">Over your {threshold}% mark</span> : null}
      </p>
    </div>
  );
}
