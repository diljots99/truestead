"use client";

import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { displayDate } from "@/lib/dates";
import { areaLabel, type GrantRow } from "@/lib/insurance";
import { useSend } from "@/lib/useSend";

const STATUS: Record<GrantRow["status"], string> = {
  active: "Active",
  expired: "Expired",
  revoked: "Withdrawn",
};

/** Who can see which part of which policy, until when, with a way to withdraw access at once. */
export function GrantList({ grants, names }: { grants: GrantRow[]; names: Record<string, string> }) {
  const { send, problem } = useSend();
  if (grants.length === 0) {
    return (
      <p className="text-fg-secondary">
        You have not shared any policy. Only you and the people on a policy see it.
      </p>
    );
  }
  return (
    <div className="space-y-2">
      <FormProblem text={problem} />
      <ul className="space-y-2">
        {grants.map((g) => (
          <li key={g.id} className="rounded-control border border-line-subtle p-3 text-sm">
            <p className="font-medium">
              {names[g.grantee_person_id] ?? "Someone"}: {STATUS[g.status]}
              {g.expires_at ? `, until ${displayDate(g.expires_at.slice(0, 10))}` : ""}
            </p>
            <p className="text-fg-secondary">
              {g.areas
                .map((a) => `${areaLabel(a.area)} (${a.access === "read" ? "view" : "view and change"})`)
                .join(", ")}
            </p>
            {g.status === "active" ? (
              <button
                type="button"
                className={`${BUTTON_SECONDARY} mt-2`}
                onClick={() => void send("POST", `/insurance/grants/${g.id}/revoke`)}
              >
                Withdraw access
              </button>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}
