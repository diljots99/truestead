import { percentWords, type ReturnsResult } from "@/lib/investments";

interface Props {
  result: Pick<ReturnsResult, "xirr" | "xirr_reason" | "cagr" | "absolute" | "label">;
}

/**
 * The three return measures side by side. A rate that couldn't be worked out says Unknown and why,
 * never 0% (Principle I); the label says these are not investment advice.
 */
export function ReturnBreakdown({ result }: Props) {
  const rows: [string, string | null][] = [
    ["Annualised return (XIRR)", result.xirr],
    ["Compound annual growth (CAGR)", result.cagr],
    ["Absolute return", result.absolute],
  ];
  return (
    <section aria-label="Returns" className="space-y-2">
      <dl className="grid gap-3 md:grid-cols-3">
        {rows.map(([name, rate]) => (
          <div key={name}>
            <dt className="text-sm text-fg-secondary">{name}</dt>
            <dd className={rate === null ? "text-money-unknown" : "tabular"}>{percentWords(rate)}</dd>
          </div>
        ))}
      </dl>
      {result.xirr === null && result.xirr_reason ? (
        <p className="text-sm text-fg-secondary">{result.xirr_reason}</p>
      ) : null}
      <p className="text-sm text-fg-secondary">{result.label}</p>
    </section>
  );
}
