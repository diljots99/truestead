import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import type { TaxSummaryView } from "@/lib/loans";

/** Interest and principal paid in a financial year, and any difference from the lender's certificate. */
export function DocumentsTab({ tax }: { tax: TaxSummaryView }) {
  return (
    <section aria-label="Tax records" className="space-y-2">
      <h2 className="text-lg font-medium">Financial year {tax.financial_year}</h2>
      <p>
        Interest paid <Money value={tax.interest_paid} />, principal repaid{" "}
        <Money value={tax.principal_repaid} />.
      </p>
      {tax.certificate_interest ? (
        <p>
          The lender&apos;s certificate says <Money value={tax.certificate_interest} />.
        </p>
      ) : (
        <p className="text-fg-secondary">No interest certificate attached yet.</p>
      )}
      {tax.flagged && tax.difference_interest ? (
        <Alert tone="warning" title="The certificate differs from your records">
          The difference is <Money value={tax.difference_interest} />.
        </Alert>
      ) : null}
    </section>
  );
}
