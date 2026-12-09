import type { Metadata } from "next";

import { PayeesTable } from "@/components/payees/PayeesTable";
import { serverApi } from "@/lib/bff";

export const metadata: Metadata = { title: "People and payees" };

export default async function PayeesPage() {
  const api = await serverApi();
  const { data } = await api.GET("/people", { params: { query: { active: true } } });
  const canEdit = Boolean(data); // the owner can list people; members are refused on writes anyway
  return (
    <div className="space-y-6">
      <div>
        <h1 className="font-serif text-3xl font-semibold">People and payees</h1>
        <p className="max-w-reading text-fg-secondary">
          This is your table of people: everyone you pay or get paid by. Say who is who: add each person&apos;s UPI ids, what they are to you, and what a payment was for. A payment
          to a UPI id you list here is matched to that person. People who live in your household are on the People
          page instead.
        </p>
      </div>
      <PayeesTable canEdit={canEdit} />
    </div>
  );
}
