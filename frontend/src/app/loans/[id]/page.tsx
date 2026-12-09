import type { Metadata } from "next";

import { AccountTransactions } from "@/components/accounts/AccountTransactions";
import { DocumentsTab } from "@/components/loans/DocumentsTab";
import { LtvPanel } from "@/components/loans/LtvPanel";
import { PaymentsTab } from "@/components/loans/PaymentsTab";
import { RatesTab } from "@/components/loans/RatesTab";
import { RefinanceDialog } from "@/components/loans/RefinanceDialog";
import { ScheduleTable } from "@/components/loans/ScheduleTable";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { transactionsTableFor } from "@/lib/accountsApi";
import { cardsGet } from "@/lib/cardsApi";
import {
  KIND_LABEL,
  type LoanView,
  type LtvView,
  type RepaymentView,
  type ScheduleViewData,
  type TaxSummaryView,
  type TermView,
  statusWords,
} from "@/lib/loans";

export const metadata: Metadata = { title: "Loan" };

export default async function LoanPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const loan = await cardsGet<LoanView>(`/loans/${id}`);
  if (!loan) {
    return (
      <Alert tone="danger" title="Couldn't load this loan">
        It may not exist, or you may not be able to see it.
      </Alert>
    );
  }
  const schedule = await cardsGet<ScheduleViewData>(`/loans/${id}/schedule`);
  const ltv = loan.kind === "gold" ? await cardsGet<LtvView>(`/loans/${id}/ltv`) : null;
  const [payments, terms, tax, table] = await Promise.all([
    cardsGet<{ results: RepaymentView[] }>(`/loans/${id}/repayments`),
    cardsGet<{ results: TermView[] }>(`/loans/${id}/terms`),
    cardsGet<TaxSummaryView>(`/loans/${id}/tax-summary`, { fy: "2026-27" }),
    transactionsTableFor(loan.financial_account_id),
  ]);
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">{loan.nickname}</h1>
      <p className="text-fg-secondary">{KIND_LABEL[loan.kind] ?? loan.kind}</p>
      <p>
        {loan.outstanding ? <Money value={loan.outstanding} /> : "Balance unknown"}{" "}
        <span className="text-sm text-fg-secondary">{statusWords(loan.outstanding_status)}</span>
      </p>
      {ltv ? <LtvPanel ltv={ltv} /> : null}
      {schedule ? <ScheduleTable data={schedule} /> : null}
      <PaymentsTab loanId={id} initial={payments?.results ?? []} accountId={loan.financial_account_id} />
      {table ? (
        <section aria-labelledby="loan-transactions" className="space-y-2">
          <h2 id="loan-transactions" className="text-lg font-semibold">
            Transactions
          </h2>
          <AccountTransactions {...table} />
        </section>
      ) : null}
      <RatesTab loanId={id} initial={terms?.results ?? []} />
      {tax ? <DocumentsTab tax={tax} /> : null}
      <RefinanceDialog loanId={id} />
    </div>
  );
}
