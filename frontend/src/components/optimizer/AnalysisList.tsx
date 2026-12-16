"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { ProtoTable } from "@/components/ui/Page";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { problemText } from "@/lib/categories";
import { dateWords } from "@/lib/networth";
import type { AnalysisSummary, Recomputation } from "@/lib/optimizer";

const MODE_WORDS = { lump_sum: "One lump sum", monthly_extra: "Extra each month" } as const;

/** Fetch one saved comparison redone on today's figures. */
export async function fetchRecomputation(
  id: string,
): Promise<{ data: Recomputation | null; problem: string | null }> {
  const response = await fetch(`/api/v1/optimizer/analyses/${id}/recomputation`, {
    credentials: "same-origin",
  });
  const json = (await response.json().catch(() => null)) as unknown;
  if (!response.ok)
    return { data: null, problem: problemText(json, "Couldn't redo that comparison. Try again.") };
  return { data: json as Recomputation, problem: null };
}

/** Saved comparisons. Reopening one shows what you saw then beside today's figures, and says what
 * changed in the inputs, so a different answer is never a surprise. */
export function AnalysisList({ analyses, newDesign = false }: { analyses: AnalysisSummary[]; newDesign?: boolean }) {
  const [open, setOpen] = useState<{ id: string; data: Recomputation } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function reopen(id: string) {
    const out = await fetchRecomputation(id);
    setProblem(out.problem);
    setOpen(out.data ? { id, data: out.data } : null);
  }

  if (analyses.length === 0) {
    return <p className="text-sm text-fg-secondary">You haven&apos;t saved a comparison yet.</p>;
  }
  return (
    <div className="space-y-4">
      {newDesign ? (
        <ProtoTable
          caption="Saved comparisons, then and now"
          columns={[{ h: "Saved on" }, { h: "Comparison" }, { h: "How" }, { h: "Action" }]}
          rows={analyses.map((a) => [
            dateWords(a.as_of),
            a.title,
            MODE_WORDS[a.mode],
            <button key="b" type="button" className={BUTTON_SECONDARY} onClick={() => reopen(a.id)}>
              Compare with today<span className="sr-only">: {a.title}</span>
            </button>,
          ])}
        />
      ) : (
      <ul className="space-y-2">
        {analyses.map((a) => (
          <li
            key={a.id}
            className="flex flex-wrap items-center gap-3 rounded-control border border-line-default p-3"
          >
            <div className="flex-1">
              <p className="font-medium">{a.title}</p>
              <p className="text-sm text-fg-secondary">
                {MODE_WORDS[a.mode]}, as of {dateWords(a.as_of)}
              </p>
            </div>
            <button type="button" className={BUTTON_SECONDARY} onClick={() => reopen(a.id)}>
              Compare with today
            </button>
          </li>
        ))}
      </ul>
      )}
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
      {open ? (
        <section aria-live="polite" className="space-y-3">
          <h2 className="font-medium">Then and now</h2>
          {open.data.engine_changed ? (
            <p className="text-sm text-fg-secondary">
              The way this is worked out has changed since you saved it, so figures may differ for that reason
              alone.
            </p>
          ) : null}
          {open.data.changed_inputs.length === 0 ? (
            <p className="text-sm text-fg-secondary">Nothing it was based on has changed.</p>
          ) : (
            <ul className="list-disc space-y-1 pl-5 text-sm">
              {open.data.changed_inputs.map((c, i) => (
                <li key={`${c.field}-${c.loan_id}-${i}`}>{c.explanation}</li>
              ))}
            </ul>
          )}
          <p className="text-sm">
            What you can safely prepay: then <Money value={open.data.saved.capacity.capacity} />, now{" "}
            <Money value={open.data.current.capacity.capacity} />.
          </p>
        </section>
      ) : null}
    </div>
  );
}
