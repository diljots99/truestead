import type { Metadata } from "next";

import { ReportBuilder } from "@/components/reports/ReportBuilder";
import { PageHeader, SectionCard } from "@/components/ui/Page";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { requestToday } from "@/lib/today";

export const metadata: Metadata = { title: "Reports" };

export default async function ReportsPage() {
  if (await newDesignOn()) {
    return (
      <div className="space-y-4">
        <PageHeader
          title="Report builder"
          description="Build a report: income and expense, balance sheet, cash flow and more. Export asks you to confirm."
        />
        <SectionCard title="Build a report">
          <ReportBuilder today={await requestToday()} />
        </SectionCard>
      </div>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Reports</h1>
      <p className="text-fg-secondary">
        Pick a report and a period. Every figure comes from your recorded entries, and each report says
        how settled the data is.
      </p>
      <ReportBuilder today={await requestToday()} />
    </div>
  );
}
