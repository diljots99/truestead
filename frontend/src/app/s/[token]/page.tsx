import type { Metadata } from "next";

import { ShareUnlock } from "@/components/reports/ShareUnlock";
import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Shared report", robots: { index: false, follow: false } };

export default async function SharedReportPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  if (await newDesignOn()) {
    return (
      <main className="mx-auto max-w-lg space-y-4 p-6">
        <PageHeader
          title="A report shared with you"
          description="Enter the password you were given. You then see read-only totals; nothing here can be changed."
        />
        <ShareUnlock token={token} />
      </main>
    );
  }
  return (
    <main className="mx-auto max-w-lg space-y-4 p-6">
      <h1 className="font-serif text-3xl font-semibold">A report shared with you</h1>
      <p className="text-fg-secondary">Enter the password you were given to download it.</p>
      <ShareUnlock token={token} />
    </main>
  );
}
