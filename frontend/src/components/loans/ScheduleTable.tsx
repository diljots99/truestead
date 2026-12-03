import { Money } from "@/components/Money";
import { ProjectionBanner } from "@/components/loans/ProjectionBanner";
import { Alert } from "@/components/ui/Alert";
import type { ScheduleViewData } from "@/lib/loans";

/** Past rows are facts; future rows are labelled projections. No inputs, no projection. */
export function ScheduleTable({ data }: { data: ScheduleViewData }) {
  if (!data.projection_available && data.rows.length === 0) {
    return (
      <Alert tone="warning" title="No schedule yet">
        {data.reason ?? "There isn't enough recorded to work out a schedule."}
      </Alert>
    );
  }
  return (
    <div className="space-y-3">
      {data.projection_available ? <ProjectionBanner assumptions={data.assumptions} /> : null}
      <table className="w-full text-sm">
        <caption className="sr-only">Repayment schedule</caption>
        <thead>
          <tr className="text-left">
            <th scope="col">Date</th>
            <th scope="col">Type</th>
            <th scope="col">Payment</th>
            <th scope="col">Interest</th>
            <th scope="col">Principal</th>
            <th scope="col">Left to pay</th>
          </tr>
        </thead>
        <tbody>
          {data.rows.map((row) => (
            <tr key={`${row.kind}-${row.due_date}`}>
              <td>{row.due_date}</td>
              <td>{row.kind === "fact" ? "Paid" : "Projection"}</td>
              <td>
                <Money value={row.emi} />
              </td>
              <td>
                <Money value={row.interest} />
              </td>
              <td>
                <Money value={row.principal} />
              </td>
              <td>{row.closing ? <Money value={row.closing} /> : "Unknown"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
