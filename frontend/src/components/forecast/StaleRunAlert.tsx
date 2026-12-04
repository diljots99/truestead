import { Alert } from "@/components/ui/Alert";
import { type Provenance, freshnessWords } from "@/lib/forecast";

/** Says how fresh the forecast is, and says so plainly when the latest attempt failed. */
export function StaleRunAlert({ provenance }: { provenance: Provenance }) {
  if (provenance.status === "current") {
    return <p className="text-sm text-fg-secondary">{freshnessWords(provenance)}</p>;
  }
  return (
    <Alert tone="warning" title="This forecast may be out of date" live>
      <p>{freshnessWords(provenance)}</p>
      {provenance.stale_reason ? <p>Why: {provenance.stale_reason}</p> : null}
    </Alert>
  );
}
