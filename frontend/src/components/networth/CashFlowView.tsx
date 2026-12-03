import Decimal from "decimal.js";
import Link from "next/link";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { type CashFlow, causeWords, monthWords, rateWords } from "@/lib/networth";

/** The month in plain words: what came in, what went out, what was saved and where it went. */
export function CashFlowView({ flow }: { flow: CashFlow }) {
  const use = flow.where_it_went;
  return (
    <section
      aria-label={`Saved in ${monthWords(flow.month)}`}
      className="space-y-3 rounded-card border border-line-subtle bg-surface p-4"
    >
      <h2 className="text-sm font-medium text-fg-secondary">
        {flow.month_to_date ? "Saved so far in " : "Saved in "}
        {monthWords(flow.month)}
      </h2>
      <p className="font-serif text-3xl font-semibold">
        <Money value={flow.net_savings} />
      </p>
      <p className="text-sm">
        Savings rate: <strong>{rateWords(flow.savings_rate)}</strong>
        {flow.savings_rate_take_home_only !== null &&
        flow.savings_rate !== flow.savings_rate_take_home_only ? (
          <span className="text-fg-secondary">
            {" "}
            ({rateWords(flow.savings_rate_take_home_only)} counting take-home pay only)
          </span>
        ) : null}
      </p>
      <dl className="grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
        <dt className="text-fg-secondary">Take-home pay and other income</dt>
        <dd className="text-right">
          <Money value={flow.income_take_home} />
        </dd>
        {flow.contributions.map((c) => (
          <div key={c.kind} className="col-span-2 grid grid-cols-subgrid">
            <dt className="text-fg-secondary">{causeWords(c.kind)}</dt>
            <dd className="text-right">{c.amount ? <Money value={c.amount} /> : "Unknown"}</dd>
          </div>
        ))}
        <dt className="text-fg-secondary">Spent</dt>
        <dd className="text-right">
          <Money value={flow.expenses} />
        </dd>
      </dl>
      {flow.unknown_contribution_notice ? (
        <Alert tone="info" title="Some contributions are not counted">
          {flow.unknown_contribution_notice}
        </Alert>
      ) : null}
      {!new Decimal(flow.includes_uncategorised.amount).isZero() ? (
        <p className="text-sm text-fg-secondary">
          Includes <Money value={flow.includes_uncategorised} /> not categorised yet.{" "}
          {flow.triage_link ? (
            <Link className="text-fg-link underline hover:text-fg-link-hover" href={flow.triage_link}>
              Categorise it
            </Link>
          ) : null}
        </p>
      ) : null}
      {use ? (
        <div className="space-y-1 text-sm">
          <h3 className="font-medium">Where it went</h3>
          <ul>
            <li>
              Invested: <Money value={use.net_invested} />
            </li>
            <li>
              Loan principal paid: <Money value={use.loan_principal_repaid} />
            </li>
            <li>
              Change in cash: <Money value={use.change_in_cash} />
            </li>
          </ul>
          {use.difference_causes.map((c) => (
            <p key={c.cause} className="text-fg-secondary">
              {causeWords(c.cause)}: <Money value={c.amount} />
            </p>
          ))}
        </div>
      ) : null}
    </section>
  );
}
