import type { Metadata } from "next";

import { SavedScreen } from "@/components/records/SavedScreen";
import { SavedReports } from "@/components/reports/SavedReports";
import { PageHeader } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "Saved reports" };

export default async function SavedReportsPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader title="Saved reports" description="Saved reports. Run one again." />
        <SavedScreen />
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Saved reports</h1>
      <SavedReports />
    </div>
  );
}
