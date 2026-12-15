import type { Metadata } from "next";
import Link from "next/link";

import { UploadStatements } from "@/components/imports/UploadStatements";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { InvestmentsFormScreen } from "@/components/wealth/InvestmentsScreens";
import { NotAvailableYet } from "@/components/ui/Page";

export const metadata: Metadata = { title: "Import investment statements" };

export default async function ImportPage() {
  if (await newDesignOn()) {
    return (
      <InvestmentsFormScreen title="Import investment statements" current="/investments/import">
        <p className="max-w-reading text-fg-secondary">
          Upload a mutual fund, demat, EPF or NPS statement. Nothing is recorded until each balance checks out and you confirm it.
        </p>
        <UploadStatements />
        <NotAvailableYet>A list of files you already imported is not shown here yet.</NotAvailableYet>
      </InvestmentsFormScreen>
    );
  }
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl">Import investment statements</h1>
      <p className="max-w-reading text-fg-secondary">
        Upload a mutual fund, demat, EPF or NPS statement. Nothing is recorded until each balance checks out
        and you confirm it.
      </p>
      <UploadStatements />
      <p>
        <Link href="/investments/discrepancies" className="underline">
          Differences with your statements
        </Link>
      </p>
    </main>
  );
}
