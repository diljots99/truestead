import type { Metadata } from "next";

import { ShareUnlock } from "@/components/reports/ShareUnlock";

export const metadata: Metadata = { title: "Shared report", robots: { index: false, follow: false } };

export default async function SharedReportPage({ params }: { params: Promise<{ token: string }> }) {
  const { token } = await params;
  return (
    <main className="mx-auto max-w-lg space-y-4 p-6">
      <h1 className="font-serif text-3xl font-semibold">A report shared with you</h1>
      <p className="text-fg-secondary">Enter the password you were given to download it.</p>
      <ShareUnlock token={token} />
    </main>
  );
}
