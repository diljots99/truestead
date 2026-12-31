"use client";

import { useState } from "react";

import { GoalProgress } from "@/components/goals/GoalProgress";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import type { Goal } from "@/lib/goals";
import { useSend } from "@/lib/useSend";

/** Goals in priority order. Move up and Move down are real buttons, so reordering needs no mouse. */
export function ReorderList({ goals, canReorder, bare = false }: { goals: Goal[]; canReorder: boolean; bare?: boolean }) {
  const { send, problem } = useSend();
  const [announce, setAnnounce] = useState("");

  async function move(index: number, by: -1 | 1) {
    const order = goals.map((g) => g.id);
    [order[index], order[index + by]] = [order[index + by], order[index]];
    if (await send("POST", "/goals/reorder", { goal_ids: order })) {
      setAnnounce(`${goals[index].name} moved ${by === -1 ? "up" : "down"}.`);
    }
  }

  return (
    <div className="space-y-3">
      <p role="status" className="sr-only">{announce}</p>
      {problem ? <Alert tone="danger" title="Couldn't change the order" live>{problem}</Alert> : null}
      <ol className="space-y-3">
        {goals.map((goal, i) => (
          <li key={goal.id} className="space-y-2">
            {bare ? <span className="font-medium">{goal.name}</span> : <GoalProgress goal={goal} />}
            {canReorder ? (
              <div className="flex gap-2">
                <button type="button" className={BUTTON_SECONDARY} disabled={i === 0} onClick={() => move(i, -1)}>
                  Move {goal.name} up
                </button>
                <button
                  type="button"
                  className={BUTTON_SECONDARY}
                  disabled={i === goals.length - 1}
                  onClick={() => move(i, 1)}
                >
                  Move {goal.name} down
                </button>
              </div>
            ) : null}
          </li>
        ))}
      </ol>
    </div>
  );
}
