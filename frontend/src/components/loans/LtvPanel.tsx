import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import type { LtvView } from "@/lib/loans";

/** Loan-to-value for a gold loan, with the rates at which it would reach each threshold. */
export function LtvPanel({ ltv }: { ltv: LtvView }) {
  if (ltv.ltv_percent === null) {
    return (
      <Alert tone="warning" title="Loan-to-value unknown">
        {ltv.reason ?? "There is no gold rate to value the pledge."}
      </Alert>
    );
  }
  return (
    <section aria-label="Loan to value" className="space-y-1">
      <p>
        Loan-to-value is <strong>{ltv.ltv_percent}%</strong> ({ltv.status}). You are warned at{" "}
        {ltv.warning_percent}%.
      </p>
      {ltv.warning_trigger_rate ? (
        <p>
          That happens if gold falls to <Money value={ltv.warning_trigger_rate} /> a gram.
        </p>
      ) : null}
      {ltv.limit_trigger_rate && ltv.max_percent ? (
        <p>
          The lender&apos;s limit of {ltv.max_percent}% is reached at <Money value={ltv.limit_trigger_rate} />{" "}
          a gram.
        </p>
      ) : null}
    </section>
  );
}
