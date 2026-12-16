import type { Metadata } from "next";

import { NewPaymentForm, type OpenBill } from "@/components/payments/NewPaymentForm";
import { PageHeader } from "@/components/ui/Page";
import { serverApi } from "@/lib/bff";
import { householdToday } from "@/lib/dates";
import { displayDate } from "@/lib/dates";
import type { UpcomingList } from "@/lib/obligations";
import { obligationsGet } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "New payment" };

export default async function NewPaymentPage() {
  const api = await serverApi();
  const [accounts, upcoming] = await Promise.all([
    api.GET("/financial-accounts", { params: { query: { basis: "responsibility" } } }),
    obligationsGet<UpcomingList>("/upcoming", { horizon_days: "90" }),
  ]);
  const money = (accounts.data?.results ?? [])
    .filter((a) => a.type !== "credit_card" && a.type !== "fixed_deposit" && a.type !== "recurring_deposit")
    .map((a) => ({ id: a.id ?? "", name: a.nickname ?? "" }));
  const bills: OpenBill[] = (upcoming?.items ?? [])
    .filter((i) => i.amount && !["paid", "paid_in_advance", "skipped", "waived", "cancelled"].includes(i.status))
    .map((i) => ({
      id: i.id,
      name: i.payee_label,
      period: "",
      due: displayDate(i.due_date),
      left: (i.remainder ?? i.amount)!.amount,
    }));
  return (
    <div className="space-y-4">
      <PageHeader
        title="New payment"
        description="One payment can settle any number of bills. Truestead records it; it does not send money."
      />
      <NewPaymentForm accounts={money} bills={bills} today={householdToday()} />
    </div>
  );
}
