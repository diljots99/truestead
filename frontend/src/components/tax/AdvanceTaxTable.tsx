"use client";

import { Money } from "@/components/Money";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import { dateWords } from "@/lib/networth";
import type { AdvanceSchedule } from "@/lib/tax";
import { useSend } from "@/lib/useSend";

/** The advance-tax instalments, with an estimate of interest for any shortfall. */
export function AdvanceTaxTable({
  schedule,
  person,
  year,
  newDesign = false,
}: {
  schedule: AdvanceSchedule;
  person: string;
  year: number;
  newDesign?: boolean;
}) {
  const { send, problem } = useSend();
  if (!schedule.applies) {
    return <p>{schedule.reason ?? "Advance tax does not apply to this estimate."}</p>;
  }
  const unlinked = schedule.instalments.some((i) => !i.obligation_ref);
  return (
    <div className="space-y-3">
      {newDesign ? (
        <ProtoTable
          caption="Advance tax instalments and interest if late. Estimate."
          columns={[{ h: "Due" }, { h: "Cumulative share" }, { h: "Due by then", num: true }, { h: "Paid", num: true }, { h: "Shortfall", num: true }, { h: "Interest if late", num: true }]}
          rows={schedule.instalments.map((i) => [
            `${dateWords(i.due_date)}${i.past_due ? " (date has passed)" : ""}`,
            `${i.cumulative_percent}%`,
            <Money key="d" value={i.cumulative_due} />,
            <Money key="p" value={i.paid} />,
            <Money key="s" value={i.shortfall} />,
            <Money key="i" value={i.interest_estimate} />,
          ])}
        />
      ) : (
      <table className="w-full text-sm">
        <caption className="sr-only">Advance tax instalments</caption>
        <thead>
          <tr className="text-left text-fg-secondary">
            <th scope="col">Due</th>
            <th scope="col">Cumulative share</th>
            <th scope="col">Due by then</th>
            <th scope="col">Paid</th>
            <th scope="col">Shortfall</th>
            <th scope="col">Interest if late (estimate)</th>
          </tr>
        </thead>
        <tbody>
          {schedule.instalments.map((i) => (
            <tr key={i.id} className="border-t border-line-subtle">
              <td>
                {dateWords(i.due_date)}
                {i.past_due ? <span className="ml-2 text-xs">(date has passed)</span> : null}
              </td>
              <td>{i.cumulative_percent}%</td>
              <td>
                <Money value={i.cumulative_due} />
              </td>
              <td>
                <Money value={i.paid} />
              </td>
              <td>
                <Money value={i.shortfall} />
              </td>
              <td>
                <Money value={i.interest_estimate} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      )}
      {unlinked ? (
        <button
          type="button"
          className={BUTTON_SECONDARY}
          onClick={() => send("POST", `/tax/people/${person}/advance-tax?financial_year=${year}`, {})}
        >
          Add these dates to your bills
        </button>
      ) : (
        <p className="text-sm text-fg-secondary">These dates are on your bills.</p>
      )}
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
        </p>
      ) : null}
    </div>
  );
}
