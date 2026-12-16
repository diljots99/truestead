import type { Metadata } from "next";
import { Suspense } from "react";

import { PaymentsList } from "@/components/payments/PaymentsList";
import { Alert } from "@/components/ui/Alert";
import { LinkButton, PageHeader } from "@/components/ui/Page";
import { Skeleton } from "@/components/ui/Skeleton";
import type { BillPayment } from "@/lib/obligations";
import { obligationsGetAll } from "@/lib/obligationsApi";

export const metadata: Metadata = { title: "Payments" };

type Search = Promise<{ show?: string }>;

async function Loader({ searchParams }: { searchParams: Search }) {
  const { show } = await searchParams;
  const payments = await obligationsGetAll<BillPayment>("/bill-payments");
  if (!payments) {
    return (
      <Alert tone="danger" title="Couldn't load your payments">
        Try again in a moment.
      </Alert>
    );
  }
  return <PaymentsList payments={payments} show={show === "unapplied" ? "unapplied" : "all"} />;
}

export default function PaymentsPage({ searchParams }: { searchParams: Search }) {
  return (
    <div className="space-y-4">
      <PageHeader
        title="Payments"
        description="Money that left to settle bills. Open one to see which bills it covered."
        actions={<LinkButton href="/payments/new" primary>New payment</LinkButton>}
      />
      <Suspense fallback={<Skeleton label="Loading your payments" rows={4} />}>
        <Loader searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
