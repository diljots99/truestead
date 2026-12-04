import { displayDate } from "@/lib/dates";
import { type ReportStampData, stampSummary } from "@/lib/reports";

/** What the reader needs to trust a report: when it was made, how settled the data is, its
 * fingerprint. Words, not colour alone. */
export function ReportStamp({ stamp }: { stamp: ReportStampData }) {
  return (
    <p className="text-sm text-fg-secondary">
      Generated {displayDate(stamp.generated_at.slice(0, 10))} · {stampSummary(stamp)} · Fingerprint{" "}
      <span className="font-mono">{stamp.result_hash.slice(0, 12)}</span>
    </p>
  );
}
