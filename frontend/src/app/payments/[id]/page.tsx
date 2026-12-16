import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { openBills } from "@/app/payments/openBills";
import { PaymentView } from "@/components/payments/PaymentView";
import { LinkButton, PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import type { BillPayment } from "@/lib/obligations";
import { obligationsGet } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "Payment" };

async function Loader({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const payment = await obligationsGet<BillPayment>(`/bill-payments/${id}`);
  if (payment) return <PaymentView payment={payment} open={(await openBills()) ?? []} />;
  return (
    <div className="space-y-4">
      <p>
        <Link href="/payments" className="text-sm text-fg-link underline">
          ← Payments
        </Link>
      </p>
      <PageHeader
        title="Payment not found"
        description="It may have been removed, or belong to someone else in the household."
        actions={<LinkButton href="/payments">Back to payments</LinkButton>}
      />
    </div>
  );
}

export default function PaymentPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton label="Loading the payment" rows={4} />}>
      <Loader params={params} />
    </Suspense>
  );
}
