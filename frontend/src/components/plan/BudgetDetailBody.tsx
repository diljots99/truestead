import Link from "next/link";

import { Money } from "@/components/Money";
import { BudgetCard } from "@/components/plan/BudgetCard";
import { BackLink } from "@/components/plan/PlanParts";
import type { BudgetRow } from "@/components/budgets/BudgetMeter";
import type { BudgetTransaction } from "@/components/budgets/BudgetTransactions";
import { ProtoCard, ProtoTable } from "@/components/ui/Page";
import { displayDate } from "@/lib/dates";
import { inr } from "@/lib/f05";

/** One budget: its card, then the transactions that count toward what was spent (new design). */
export function BudgetDetailBody({
  label,
  row,
  transactions,
}: {
  label: string;
  row: BudgetRow;
  transactions: BudgetTransaction[];
}) {
  return (
    <div className="space-y-4">
      <BackLink href="/budgets">Budgets</BackLink>
      <div className="grid gap-3 sm:grid-cols-2">
        <BudgetCard label={label} row={row} />
        <ProtoCard title="This month">
          <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1 text-sm">
            <dt className="text-fg-secondary">Plan</dt>
            <dd><Money value={inr(row.plan)} /></dd>
            <dt className="text-fg-secondary">Spent</dt>
            <dd><Money value={inr(row.actual)} /></dd>
            <dt className="text-fg-secondary">Carried in</dt>
            <dd><Money value={inr(row.carry_in)} /></dd>
          </dl>
        </ProtoCard>
      </div>
      <ProtoTable
        caption={`What counts toward ${label}`}
        columns={[{ h: "Date" }, { h: "What" }, { h: "Amount", num: true }]}
        rows={transactions.map((t) => [
          displayDate(t.date),
          <Link key="d" href={`/entries/${t.entry_id}`} className="text-fg-link underline">
            {t.description}
          </Link>,
          <Money key="a" value={inr(t.amount)} flow="out" />,
        ])}
        empty="No transactions in this budget yet this month."
      />
    </div>
  );
}
