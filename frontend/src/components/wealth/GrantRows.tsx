"use client";

import { BUTTON_SECONDARY } from "@/components/ui/field";
import { ProtoTable, StatusChip } from "@/components/ui/Page";
import { displayDate } from "@/lib/dates";
import { areaLabel, type GrantRow } from "@/lib/insurance";
import { useSend } from "@/lib/useSend";

const STATUS: Record<GrantRow["status"], string> = { active: "Active", expired: "Expired", revoked: "Withdrawn" };

/** Who else may see insurance details: person, what they can see, and a way to remove access. */
export function GrantTable({ grants, names }: { grants: GrantRow[]; names: Record<string, string> }) {
  const { send, problem } = useSend();
  return (
    <div className="space-y-2">
      <ProtoTable
        caption="Who else may see insurance details"
        columns={[{ h: "Person" }, { h: "Can see" }, { h: "State" }, { h: "Action" }]}
        rows={grants.map((g) => [
          names[g.grantee_person_id] ?? "Someone",
          g.areas.map((a) => `${areaLabel(a.area)} (${a.access === "read" ? "view" : "view and change"})`).join(", ") || "Nothing",
          <span key="s">
            <StatusChip tone={g.status === "active" ? "success" : "neutral"}>{STATUS[g.status]}</StatusChip>
            {g.expires_at ? <span className="block text-fg-secondary">until {displayDate(g.expires_at.slice(0, 10))}</span> : null}
          </span>,
          g.status === "active" ? (
            <button key="a" type="button" className={BUTTON_SECONDARY} onClick={() => void send("POST", `/insurance/grants/${g.id}/revoke`)}>
              Remove<span className="sr-only"> {names[g.grantee_person_id] ?? "access"}</span>
            </button>
          ) : (
            "–"
          ),
        ])}
        empty="You have not shared any policy. Only you and the people on a policy see it."
      />
      {problem ? <p role="alert" className="text-sm text-danger-fg">{problem}</p> : null}
    </div>
  );
}
