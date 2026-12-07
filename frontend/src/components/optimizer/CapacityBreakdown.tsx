import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { dateWords } from "@/lib/networth";
import { type Capacity, limitingWords } from "@/lib/optimizer";

/** What can safely go to prepayments: the four parts, then what limits it. */
export function CapacityBreakdown({ capacity }: { capacity: Capacity }) {
  const rows: [string, Capacity["capacity"] | null, string][] = [
    ["Money available now", capacity.available_now, "plus"],
    [
      capacity.notice_days
        ? `Money you can reach in ${capacity.notice_days} days`
        : "Money you can reach with notice",
      capacity.accessible_with_notice,
      "plus",
    ],
    ["Emergency reserve to keep", capacity.emergency_target, "minus"],
    ["Bills due in the next 30 days", capacity.dues_30d, "minus"],
  ];
  const unknown = capacity.unknown_parts.length > 0;
  return (
    <section aria-labelledby="optimizer-capacity" className="space-y-3">
      <h2 id="optimizer-capacity" className="font-medium">
        What you can safely prepay
      </h2>
      <p className="font-serif text-3xl font-semibold">
        {unknown ? "Unknown" : <Money value={capacity.capacity} />}
      </p>
      {unknown ? (
        <Alert tone="warning" title="Some figures are missing">
          We can&apos;t say how much is safe until we know:{" "}
          {capacity.unknown_parts.join(", ").replaceAll("_", " ")}.
        </Alert>
      ) : (
        <p className="text-sm text-fg-secondary">{limitingWords(capacity, dateWords)}</p>
      )}
      <dl className="grid gap-2 text-sm sm:grid-cols-2">
        {rows.map(([label, value, sign]) => (
          <div
            key={label}
            className="flex justify-between gap-3 rounded-control border border-line-default p-3"
          >
            <dt>
              <span className="text-fg-secondary">{sign === "plus" ? "+ " : "− "}</span>
              {label}
            </dt>
            <dd>
              <Money value={value} />
            </dd>
          </div>
        ))}
      </dl>
      {capacity.emergency_target_confirm_needed ? (
        <Alert tone="info" title="Check the emergency reserve">
          No emergency goal is set, so six months of EMIs is used. Confirm it or set your own.
        </Alert>
      ) : null}
      {capacity.forecast_capacity === null && capacity.forecast_reason ? (
        <p className="text-sm text-fg-secondary">Forecast not checked: {capacity.forecast_reason}</p>
      ) : null}
      {capacity.breach ? (
        <Alert tone="warning" title="That amount is more than is safe">
          {capacity.breach.first_breach_date
            ? `Your forecast would run short from ${dateWords(capacity.breach.first_breach_date)}.`
            : "It would eat into your emergency reserve."}
        </Alert>
      ) : null}
    </section>
  );
}
