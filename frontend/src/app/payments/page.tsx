import type { Metadata } from "next";

import { EmptyState } from "@/components/ui/EmptyState";
import { LinkButton, NotAvailableYet, PageHeader } from "@/components/ui/Page";

export const metadata: Metadata = { title: "Payments" };

export default function PaymentsPage() {
  return (
    <div className="space-y-4">
      <PageHeader
        title="Payments"
        description="Money that left to settle bills. Open one to see which bills it covered."
        actions={<LinkButton href="/payments/new" primary>New payment</LinkButton>}
      />
      <NotAvailableYet>
        Payments that cover many bills are not stored yet. Until they are, mark a bill paid by matching a bank payment on the bill itself.
      </NotAvailableYet>
      <EmptyState
        title="No payments here"
        body="When you record a payment, it shows here with the bills it covered, newest first."
        action={<LinkButton href="/upcoming">See what is coming up</LinkButton>}
      />
    </div>
  );
}
