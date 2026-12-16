import Link from "next/link";

import { HealthTabs } from "@/components/home/HomeSubTabs";
import { Alert } from "@/components/ui/Alert";
import { PageHeader, ProtoCard, ProtoTable, StatGrid, StatusChip } from "@/components/ui/Page";
import { type Component, type Score, bandLabel, dateWords, metricWords, unknownWords } from "@/lib/health";

const figure = (c: Component) =>
  c.status === "known"
    ? metricWords(c.metric, c.metric_unit)
    : c.status === "unknown"
      ? unknownWords(c.unknown_reason, c.unknown_message)
      : "Not counted: its weight is 0%";

const staleWords = (c: Component) =>
  c.stale_accounts
    .map((a) => (a.last_reconciled ? `${a.name} checked ${dateWords(a.last_reconciled)}` : `${a.name} never checked`))
    .join(", ");

/** Home > Health score (the prototype's health page): the score, then one row for each part. */
export function HealthScreen({ score }: { score: Score | null }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Health score" />
      <HealthTabs current="score" />
      {score ? (
        <Body score={score} />
      ) : (
        <Alert tone="danger" title="Couldn't load your score">
          Try again in a moment.
        </Alert>
      )}
    </div>
  );
}

function Body({ score }: { score: Score }) {
  const value = score.status === "none" ? null : score.score_display;
  const notes = score.components.flatMap((c) => [
    ...(c.gap ? [`${c.title}: ${c.gap.statement}`] : []),
    ...(c.is_stale ? [`${c.title}: out of date (${staleWords(c)}).`] : []),
    ...c.notes.map((n) => `${c.title}: ${n}`),
  ]);
  return (
    <>
      <StatGrid
        items={[
          {
            title: "Financial health score",
            value: value === null ? "No score yet" : `${value} / 100`,
            note: [
              value === null ? null : bandLabel(value),
              score.completeness_label,
              score.is_month_to_date ? "This month so far" : null,
            ]
              .filter(Boolean)
              .join(". "),
          },
        ]}
      />
      {score.facts_changed ? (
        <p className="text-sm text-fg-secondary">Some recorded facts changed after this month ended.</p>
      ) : null}
      <ProtoTable
        caption="Score from your own records"
        columns={[{ h: "Part" }, { h: "Score", num: true }, { h: "Figure" }, { h: "As of" }]}
        rows={score.components.map((c) => [
          <span key="p" className="flex flex-wrap items-center gap-2">
            <Link className="text-fg-link underline" href={`/health-score/${c.key}`}>
              {c.title}
            </Link>
            {c.key === score.weakest_component ? <StatusChip tone="warning">Weakest part</StatusChip> : null}
          </span>,
          c.status === "known" ? c.score : c.status === "unknown" ? "Unknown" : "–",
          figure(c),
          c.status === "known" ? dateWords(c.window?.end ?? score.as_of) : "–",
        ])}
      />
      {notes.length > 0 ? (
        <ProtoCard title="What would move it (estimate)">
          <ul className="list-disc space-y-1 pl-5 text-sm">
            {notes.map((n) => (
              <li key={n}>{n}</li>
            ))}
          </ul>
        </ProtoCard>
      ) : null}
      <p className="text-sm text-fg-secondary">
        {score.guidance_label} Worked out with settings version {score.settings.version_no}.
      </p>
    </>
  );
}
