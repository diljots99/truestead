import type { Metadata } from "next";
import { cookies } from "next/headers";

import { ArrearsAgeing } from "@/components/properties/ArrearsAgeing";
import { DepositPanel } from "@/components/properties/DepositPanel";
import { LateFeeForm } from "@/components/properties/LateFeeForm";
import { ReceiptForm } from "@/components/properties/ReceiptForm";
import { Alert } from "@/components/ui/Alert";
import { serverGet } from "@/lib/bff";
import { formatMoney } from "@/lib/format/money";
import { dateWords } from "@/lib/health";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";
import { inr, outstanding, rentStatusWords, type Bucket, type RentRow, type TenancyRow } from "@/lib/properties";

export const metadata: Metadata = { title: "Tenancy" };

interface RentResponse {
  items: RentRow[];
  arrears: Record<Bucket, string>;
  advance_held: string;
}

export default async function TenancyPage({ params }: { params: Promise<{ tenancyId: string }> }) {
  const { tenancyId } = await params;
  const newDesign = isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value);
  const [tenancy, rent, deposit] = await Promise.all([
    serverGet<TenancyRow>(`/tenancies/${tenancyId}`),
    serverGet<RentResponse>(`/tenancies/${tenancyId}/rent`),
    newDesign ? serverGet<{ held: string }>(`/tenancies/${tenancyId}/deposit`) : Promise.resolve(null),
  ]);
  if (!tenancy || !rent) {
    return (
      <Alert tone="danger" title="Couldn't load this tenancy">
        Try again in a moment.
      </Alert>
    );
  }
  return (
    <div className="space-y-6">
      <header>
        <h1 className="font-serif text-3xl font-semibold">{tenancy.tenant.name}</h1>
        <p className="text-fg-secondary">
          Since {dateWords(tenancy.start_date)}
          {tenancy.tenant.phone ? ` · Phone ${tenancy.tenant.phone}` : ""}
        </p>
      </header>
      <section aria-labelledby="arrears-h" className="space-y-2">
        <h2 id="arrears-h" className="text-xl font-semibold">Overdue rent</h2>
        <ArrearsAgeing buckets={rent.arrears} />
      </section>
      <section aria-labelledby="rent-h" className="space-y-2">
        <h2 id="rent-h" className="text-xl font-semibold">Rent by month</h2>
        <p className="text-xs text-fg-secondary">
          Amounts marked Expected are planned rent. Rent counts as received only when a payment is matched.
        </p>
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Rent for each month</caption>
          <thead>
            <tr className="text-fg-secondary">
              <th scope="col" className="py-1 font-medium">Month</th>
              <th scope="col" className="py-1 font-medium">Status</th>
              <th scope="col" className="py-1 text-right font-medium">Rent</th>
              <th scope="col" className="py-1 text-right font-medium">Still owed</th>
            </tr>
          </thead>
          <tbody>
            {rent.items.map((r) => (
              <tr key={r.id} className="border-t border-line-input">
                <td className="py-2">{dateWords(r.due_date)}</td>
                <td className="py-2">{rentStatusWords(r.status)}</td>
                <td className="py-2 text-right tabular-nums">{formatMoney(inr(r.amount)).text}</td>
                <td className="py-2 text-right tabular-nums">{formatMoney(inr(outstanding(r))).text}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
      <section aria-labelledby="receipt-h" className="space-y-2">
        <h2 id="receipt-h" className="text-xl font-semibold">Rent receipt</h2>
        <ReceiptForm tenancyId={tenancyId} />
      </section>
      <section aria-labelledby="fee-h" className="space-y-2">
        <h2 id="fee-h" className="text-xl font-semibold">Late fees</h2>
        <LateFeeForm tenancyId={tenancyId} />
      </section>
      {newDesign && deposit ? (
        <section aria-labelledby="deposit-h" className="space-y-2">
          <h2 id="deposit-h" className="text-xl font-semibold">Deposit and moving out</h2>
          <DepositPanel tenancyId={tenancyId} held={deposit.held} />
        </section>
      ) : null}
    </div>
  );
}
