import { Money } from "@/components/Money";
import { dateWords } from "@/lib/networth";
import { type LoanCost, eligibilityWords, pointsWords, ratePercent } from "@/lib/optimizer";

const KIND_WORDS = { loan: "Loan", card_emi: "Card EMI", card_revolving: "Card balance" } as const;
const TAX_WORDS = {
  applied: "Tax benefit counted",
  not_applicable: "No tax benefit",
  unknown: "Unknown",
} as const;

/** Every loan with its true cost: the rate after any tax benefit, the prepayment charge, whether
 * it can take a prepayment, and how it compares with an alternative use of the money. */
export function LoanCostTable({ costs }: { costs: LoanCost[] }) {
  if (costs.length === 0) {
    return (
      <p className="text-sm text-fg-secondary">
        No loans to compare yet. Add a loan and it will appear here.
      </p>
    );
  }
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Cost of each loan</caption>
        <thead>
          <tr className="border-b border-line-default text-fg-secondary">
            <th scope="col" className="py-2 pr-3 font-medium">
              Loan
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Owed
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Rate
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              After tax
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Prepayment charge
            </th>
            <th scope="col" className="py-2 pr-3 font-medium">
              Against another use
            </th>
            <th scope="col" className="py-2 font-medium">
              Can take a prepayment
            </th>
          </tr>
        </thead>
        <tbody>
          {costs.map((c) => {
            const blocked = eligibilityWords(c, dateWords);
            return (
              <tr key={c.loan_id} className="border-b border-line-default align-top">
                <th scope="row" className="py-2 pr-3 font-medium">
                  {c.label}
                  <span className="block text-xs font-normal text-fg-secondary">{KIND_WORDS[c.kind]}</span>
                  {c.data_status === "stale" ? (
                    <span className="block text-xs font-normal text-fg-secondary">
                      Not checked against a statement lately
                    </span>
                  ) : null}
                  {c.legal_holder_note ? (
                    <span className="block text-xs font-normal text-fg-secondary">{c.legal_holder_note}</span>
                  ) : null}
                </th>
                <td className="py-2 pr-3">
                  <Money value={c.outstanding_principal} />
                </td>
                <td className="py-2 pr-3 tabular">{ratePercent(c.nominal_rate)}</td>
                <td className="py-2 pr-3 tabular">
                  {ratePercent(c.effective_rate)}
                  <span className="block text-xs text-fg-secondary">
                    {c.tax_note ?? TAX_WORDS[c.tax_effect]}
                  </span>
                </td>
                <td className="py-2 pr-3 tabular">
                  {c.charge.rate_on_amount === null ? "Unknown" : ratePercent(c.charge.rate_on_amount)}
                </td>
                <td className="py-2 pr-3 tabular">{pointsWords(c.alternative_difference_pp)}</td>
                <td className="py-2">{blocked ?? "Yes"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
