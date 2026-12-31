import Link from "next/link";

import { BandCurve } from "@/components/health/BandCurve";
import { GapLine } from "@/components/health/GapLine";
import { HealthTabs } from "@/components/home/HomeSubTabs";
import { Alert } from "@/components/ui/Alert";
import { BackLink, PageHeader, ProtoCard, ProtoTable, StatGrid } from "@/components/ui/Page";
import { type ComponentDetail, dateWords, metricWords, unknownWords } from "@/lib/health";

/** One part of the score, in the health score's layout: figures, the band curve and what went into it. */
export function ComponentScreen({ detail }: { detail: ComponentDetail | null }) {
  if (!detail) {
    return (
      <Alert tone="danger" title="Couldn't load this part of the score">
        Try again in a moment.
      </Alert>
    );
  }
  const r = detail.result;
  const known = r.status === "known";
  return (
    <div className="space-y-4">
      <BackLink href="/health-score">Back to the score</BackLink>
      <PageHeader title={r.title} />
      <HealthTabs current="score" />
      <StatGrid
        items={[
          { title: "Score", value: known ? `${r.score} / 100` : "Unknown" },
          {
            title: "Figure",
            value: known ? metricWords(r.metric, r.metric_unit) : "Unknown",
            note: known ? undefined : unknownWords(r.unknown_reason, r.unknown_message),
          },
          { title: "Counts for", value: `${r.effective_weight_pct ?? r.weight_pct}%`, note: "Of the total score" },
        ]}
      />
      <GapLine gap={r.gap} />
      <ProtoCard title="How the figure becomes a score">
        <BandCurve bands={detail.bands} metric={r.metric} unit={r.metric_unit} />
      </ProtoCard>
      <ProtoTable
        caption="What went into it"
        columns={[{ h: "Figure" }, { h: "Value", num: true }, { h: "As of" }, { h: "Source" }]}
        rows={detail.inputs.map((i) => [
          i.label,
          i.value === null ? "Unknown" : metricWords(i.value, i.unit),
          i.as_of ? dateWords(i.as_of) : "Not dated",
          <span key="s">
            {i.drill_down ? (
              <Link className="text-fg-link underline" href={i.drill_down}>
                Open {i.source_module}
              </Link>
            ) : (
              i.source_module
            )}
            {i.held_by_other ? " (held by someone else)" : ""}
          </span>,
        ])}
      />
    </div>
  );
}
