import Link from "next/link";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { AllCaughtUp } from "@/components/triage/AllCaughtUp";
import { LinkButton } from "@/components/ui/Page";
import type { components } from "@/lib/api/schema";
import { monthLabel } from "@/lib/coverage";

type Gap = NonNullable<components["schemas"]["CoverageGapPage"]["results"]>[number];

const TITLE: Record<string, string> = {
  missing: "statement is missing",
  partial: "statement is only partly covered",
  received_not_reconciled: "statement is not reconciled yet",
  broken: "reconciliation is broken",
};

const BODY: Record<string, string> = {
  missing: "Balances for this month are worked out from what you recorded.",
  partial: "Some days of this month are not covered by any statement.",
  received_not_reconciled: "The statement is in. Tick its lines against your records to finish.",
  broken: "An entry changed after you reconciled it. Check it again.",
};

/** The prototype's Statements queue: one card for each month that still needs something. */
export function MissingStatements({ gaps, next }: { gaps: Gap[]; next?: string | null }) {
  if (gaps.length === 0) return <AllCaughtUp>Every month that needs a statement has one.</AllCaughtUp>;
  return (
    <div className="space-y-3">
      {gaps.map((g) => {
        const name = g.account.nickname;
        const statement = g.statement_ids?.[0];
        const check = (g.state === "received_not_reconciled" || g.state === "broken") && statement;
        const title = `${name}: ${monthLabel(g.month)} ${TITLE[g.state] ?? "statement needs a look"}`;
        return (
          <section
            key={`${g.account.id}-${g.month}`}
            aria-label={g.account.last4 ? `${title} (account ending ${g.account.last4})` : title}
            className="space-y-2 rounded-card border border-line-subtle bg-surface p-4"
          >
            <h2 className="text-base font-semibold">{title}</h2>
            {g.account.last4 ? (
              <p>
                Account <MaskedNumber accountId={g.account.id} last4={g.account.last4} compact />
              </p>
            ) : null}
            <p>{BODY[g.state] ?? "Open the account to see what is needed."}</p>
            <div className="flex flex-wrap gap-2">
              {check ? (
                <LinkButton href={`/accounts/${g.account.id}/statements/${statement}`} primary>
                  Reconcile
                </LinkButton>
              ) : (
                <LinkButton href="/imports" primary>
                  Upload statement
                </LinkButton>
              )}
              <LinkButton href={`/accounts/${g.account.id}`}>Open account</LinkButton>
            </div>
          </section>
        );
      })}
      {next ? (
        <Link href={`/coverage?cursor=${next}`} className="text-fg-link underline">
          Show more
        </Link>
      ) : null}
    </div>
  );
}
