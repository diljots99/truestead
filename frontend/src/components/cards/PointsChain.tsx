import { CircleCheck, TriangleAlert } from "lucide-react";

import { displayDate } from "@/lib/dates";
import { FLAG_WORDS, type PointsRow } from "@/lib/cards";

const dash = (n: number | null) => (n === null ? "Unknown" : n.toLocaleString("en-IN"));

/** Reward points statement by statement. Points are not money and never counted as money. */
export function PointsChain({ rows, flags }: { rows: PointsRow[]; flags: string[] }) {
  if (rows.length === 0) {
    return <p className="text-sm text-fg-secondary">No reward points have been read from a statement yet.</p>;
  }
  return (
    <div className="space-y-3">
      {flags.map((flag) => (
        <p key={flag} role="status" className="flex items-center gap-2 text-sm text-warning-fg">
          <TriangleAlert aria-hidden="true" className="size-4" />
          {FLAG_WORDS[flag] ?? flag}
        </p>
      ))}
      <table className="w-full text-sm">
        <caption className="sr-only">Reward points by statement</caption>
        <thead>
          <tr className="text-left text-fg-secondary">
            <th scope="col">Statement</th>
            <th scope="col">Opening</th>
            <th scope="col">Earned</th>
            <th scope="col">Redeemed</th>
            <th scope="col">Expired</th>
            <th scope="col">Closing</th>
            <th scope="col">Check</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.statement_date}>
              <th scope="row" className="text-left font-normal">
                {displayDate(r.statement_date)}
              </th>
              <td className="tabular">{dash(r.opening)}</td>
              <td className="tabular">{dash(r.earned)}</td>
              <td className="tabular">{dash(r.redeemed)}</td>
              <td className="tabular">{dash(r.expired)}</td>
              <td className="tabular">{dash(r.closing)}</td>
              <td>
                {r.chain_ok && r.continues_previous !== false ? (
                  <span className="inline-flex items-center gap-1 text-success-fg">
                    <CircleCheck aria-hidden="true" className="size-4" />
                    Adds up
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 text-warning-fg">
                    <TriangleAlert aria-hidden="true" className="size-4" />
                    Doesn&apos;t add up
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
