import type { Metadata } from "next";

import { openBills } from "@/app/payments/openBills";
import { periodWords } from "@/components/bills/billWords";
import { NewPaymentForm, type OpenBill } from "@/components/payments/NewPaymentForm";
import { PageHeader } from "@/components/ui/Page";
import { serverApi } from "@/lib/bff";
import { householdToday } from "@/lib/dates";
import { displayDate } from "@/lib/dates";

export const metadata: Metadata = { title: "New payment" };

export default async function NewPaymentPage({ searchParams }: { searchParams: Promise<{ bill?: string }> }) {
  const api = await serverApi();
  const [accounts, open, { bill }] = await Promise.all([
    api.GET("/financial-accounts", { params: { query: { basis: "responsibility" } } }),
    openBills(),
    searchParams,
  ]);
  const money = (accounts.data?.results ?? [])
    .filter((a) => a.type !== "credit_card" && a.type !== "fixed_deposit" && a.type !== "recurring_deposit")
    .map((a) => ({ id: a.ledger_account_id ?? "", name: a.nickname ?? "" }));
  const bills: OpenBill[] = (open ?? []).map((i) => ({
    id: i.id,
    name: i.payee_label,
    period: i.period_start ? periodWords(i.period_start, i.period_end) : "",
    due: displayDate(i.due_date),
    left: (i.remainder ?? i.amount)!.amount,
  }));
  return (
    <div className="space-y-4">
      <PageHeader
        title="New payment"
        description="One payment can settle any number of bills. Truestead records it; it does not send money."
      />
      <NewPaymentForm accounts={money} bills={bills} today={householdToday()} initial={bill?.split(",") ?? []} />
    </div>
  );
}
