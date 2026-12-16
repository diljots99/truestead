import { ChangeExplanation } from "@/components/health/ChangeExplanation";
import { HistoryChart } from "@/components/health/HistoryChart";
import { HealthTabs } from "@/components/home/HomeSubTabs";
import { Alert } from "@/components/ui/Alert";
import { PageHeader, ProtoCard, ProtoTable } from "@/components/ui/Page";
import { type Explanation, type History, bandLabel, dateWords } from "@/lib/health";

/** Home > Health score > History (the prototype's score history): month-end scores, newest first. */
export function HealthHistoryScreen({
  history,
  explanation,
  view,
}: {
  history: History | null;
  explanation: Explanation | null;
  view: "at_time" | "current";
}) {
  return (
    <div className="space-y-4">
      <PageHeader title="Score history" />
      <HealthTabs current="history" />
      <p className="text-sm">
        <a className="text-fg-link underline" href={`?settings_view=${view === "at_time" ? "current" : "at_time"}`}>
          {view === "at_time" ? "Show every month with today's settings" : "Show each month with the settings it had"}
        </a>
      </p>
      {history ? (
        <>
          <ProtoTable
            caption="Score at each month end"
            columns={[{ h: "Month end" }, { h: "Score", num: true }, { h: "Band" }, { h: "Note" }]}
            empty="No month-end scores yet."
            rows={[...history.items]
              .sort((a, b) => b.month_end.localeCompare(a.month_end))
              .map((i) => [
                dateWords(i.month_end),
                i.score_display === null ? "No score" : String(i.score_display),
                bandLabel(i.score_display),
                i.status === "partial" ? "Part of the data" : i.facts_changed ? "Facts changed since" : "",
              ])}
          />
          {history.items.length > 0 ? (
            <ProtoCard title="Score over time">
              <HistoryChart history={history} table={false} />
            </ProtoCard>
          ) : null}
        </>
      ) : (
        <Alert tone="danger" title="Couldn't load the history">
          Try again in a moment.
        </Alert>
      )}
      {explanation ? <ChangeExplanation explanation={explanation} /> : null}
    </div>
  );
}
