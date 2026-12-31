import type { Metadata } from "next";

import { PayeesTable } from "@/components/payees/PayeesTable";
import { PayeesScreen } from "@/components/peopleplace/PayeesScreen";
import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "People you pay" };

export default async function PayeesPage() {
  const api = await serverApi();
  const me = await api.GET("/document-vault/health"); // owner only, as on the documents page
  const canEdit = Boolean(me.data);
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Payees"
          description="Everyone you pay or get paid by, with their UPI ids. A payment to a UPI id you list here is matched to that person. The people in your household are under Household."
        />
        <PayeesScreen canEdit={canEdit} />
      </div>
    );
  }
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">People you pay</h1>
        <p className="max-w-reading text-fg-secondary">
          Everyone you pay or get paid by, such as a landlord, a shop or an employer. Say who is who: add each person&apos;s UPI ids, what they are to you, and what a payment was for. A payment
          to a UPI id you list here is matched to that person. The people in your household are on the Household members page instead.
        </p>
      </div>
      <PayeesTable canEdit={canEdit} />
    </div>
  );
}
