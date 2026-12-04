import type { Metadata } from "next";

import { SavedReports } from "@/components/reports/SavedReports";

export const metadata: Metadata = { title: "Saved reports" };

export default function SavedReportsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Saved reports</h1>
      <SavedReports />
    </div>
  );
}
