import Decimal from "decimal.js";

import { Money } from "@/components/Money";
import type { DeductionSection } from "@/lib/tax";

/** How much of a section's limit is used, in words and in a bar (never colour alone). */
export function DeductionRoomBar({ section }: { section: DeductionSection }) {
  const limit = section.limit ? new Decimal(section.limit.amount) : null;
  const used = limit && limit.gt(0) ? Decimal.min(new Decimal(section.allowed.amount).div(limit), 1) : null;
  return (
    <div className="space-y-1 text-sm">
      <p className="font-medium">{section.name}</p>
      {used ? (
        <div
          role="progressbar"
          aria-label={`${section.name} limit used`}
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={Math.round(used.mul(100).toNumber())}
          className="h-2 w-full rounded-control bg-surface-sunken"
        >
          <div
            className="h-2 rounded-control bg-action-primary"
            style={{ width: `${used.mul(100).toFixed(0)}%` }}
          />
        </div>
      ) : null}
      <p className="text-fg-secondary">
        Claimed <Money value={section.claimed} />, allowed <Money value={section.allowed} />
        {section.room ? (
          <>
            , room left <Money value={section.room} />
          </>
        ) : (
          ", no limit"
        )}
        .
      </p>
    </div>
  );
}
