import type { Metadata } from "next";

import { NotAvailableYet, PageHeader, ProtoCard, ProtoTable } from "@/components/ui/Page";

export const metadata: Metadata = { title: "Sign-in" };

/** The prototype's Sign-in settings: where you are signed in. Only this browser is known; other sessions are not stored. */
export default function SignInSettingsPage() {
  return (
    <div className="space-y-4">
      <PageHeader title="Sign-in" />
      <ProtoCard title="Your sessions">
        <ProtoTable
          caption="Signed-in sessions"
          columns={[{ h: "Session" }, { h: "Last used" }, { h: "Action" }]}
          rows={[["This browser", "Now", "–"]]}
        />
      </ProtoCard>
      <NotAvailableYet>Other sessions, such as your phone, and signing them out are not stored yet.</NotAvailableYet>
    </div>
  );
}
