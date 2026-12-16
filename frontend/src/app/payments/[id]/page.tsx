import type { Metadata } from "next";
import Link from "next/link";

import { LinkButton, PageHeader } from "@/components/ui/Page";

export const metadata: Metadata = { title: "Payment" };

export default function PaymentPage() {
  return (
    <div className="space-y-4">
      <p>
        <Link href="/payments" className="text-sm text-fg-link underline">
          ← Payments
        </Link>
      </p>
      <PageHeader
        title="Payment not found"
        description="Payments that cover many bills are not stored yet, so there is none to open."
        actions={<LinkButton href="/payments">Back to payments</LinkButton>}
      />
    </div>
  );
}
