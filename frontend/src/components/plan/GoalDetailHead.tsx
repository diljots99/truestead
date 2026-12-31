import { Money } from "@/components/Money";
import { EstimateChip, BackLink } from "@/components/plan/PlanParts";
import { StatGrid } from "@/components/ui/Page";
import { type Goal, type Progress, dateWords, standingWords } from "@/lib/goals";

/** The top of one goal (new design): a link back, the name, and three headline figures. */
export function GoalDetailHead({ goal, progress }: { goal: Goal; progress: Progress | null }) {
  const standing = goal.status_estimate;
  return (
    <div className="space-y-4">
      <BackLink href="/goals">Goals</BackLink>
      <h2 className="font-serif text-2xl font-semibold">{goal.name}</h2>
      {goal.visible_progress && progress ? (
        <StatGrid
          items={[
            { title: "Saved so far", value: <Money value={progress.counted} />, note: progress.percent === null ? "No target amount yet" : `${Math.round(Number(progress.percent))}% saved` },
            { title: "Target", value: <Money value={progress.target.effective} />, note: goal.target_date ? `By ${dateWords(goal.target_date)}` : "No target date" },
            {
              title: "Where it stands",
              value: standing ? standingWords(standing.status) : "Not estimated",
              note: standing ? <EstimateChip /> : undefined,
            },
          ]}
        />
      ) : (
        <p className="text-sm text-fg-secondary">Only your own contributions to this goal are shown.</p>
      )}
    </div>
  );
}
