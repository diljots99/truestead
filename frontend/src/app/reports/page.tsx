import type { Metadata } from "next";

import { ReportBuilder } from "@/components/reports/ReportBuilder";
import { householdToday } from "@/lib/dates";

export const metadata: Metadata = { title: "Reports" };

export default function ReportsPage() {
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Reports</h1>
      <p className="text-fg-secondary">
        Pick a report and a period. Every figure comes from your recorded entries, and each report says
        how settled the data is.
      </p>
      <ReportBuilder today={householdToday()} />
    </div>
  );
}
