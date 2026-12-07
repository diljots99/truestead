import { Alert } from "@/components/ui/Alert";
import { dateWords } from "@/lib/networth";
import { approvalWords, type RuleSetRef } from "@/lib/tax";

/** Says plainly that this is an estimate, which rules it used and as of when. Never omitted. */
export function EstimateLabel({
  label,
  ruleSet,
  basisDate,
  reasons = [],
}: {
  label: string;
  ruleSet: RuleSetRef;
  basisDate?: string;
  reasons?: string[];
}) {
  return (
    <Alert tone="info" title={label}>
      <p>
        Tax rules for assessment year {ruleSet.assessment_year}, version {ruleSet.version}.{" "}
        {approvalWords(ruleSet.approval_state)}.
        {basisDate ? ` Worked out as of ${dateWords(basisDate)}.` : ""} This does not file anything.
      </p>
      {reasons.length > 0 ? (
        <ul className="mt-1 list-disc pl-5">
          {reasons.map((r) => (
            <li key={r}>{r}</li>
          ))}
        </ul>
      ) : null}
    </Alert>
  );
}
