import { CircleAlert, CircleCheck, CircleDashed, Clock } from "lucide-react";
import Link from "next/link";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { REASON_WORDS } from "@/lib/imports";

interface Row {
  account_id: string;
  name: string;
  last4?: string | null;
  status: string;
  import_id?: string | null;
  review_reasons?: string[];
}

const WORDS: Record<string, string> = {
  posted: "Posted",
  verified: "Verified, ready to post",
  in_review: "Needs you",
  processing: "Processing",
  missing: "Not received",
  not_expected: "No statement expected",
};
const ICONS: Record<string, typeof Clock> = {
  posted: CircleCheck,
  verified: CircleCheck,
  in_review: CircleAlert,
  processing: Clock,
  missing: CircleDashed,
  not_expected: CircleDashed,
};

/** One row per account for the month: what arrived and what is waiting (FR-032, US9). */
export function MonthOverview({ month, rows }: { month: string; rows: Row[] }) {
  return (
    <section aria-labelledby="overview-title" className="space-y-2">
      <h2 id="overview-title" className="text-lg font-semibold">
        This month: {month}
      </h2>
      <table className="w-full text-left text-sm">
        <caption className="sr-only">Statement status for each account this month</caption>
        <thead>
          <tr className="text-fg-secondary">
            <th scope="col" className="py-2 pr-3 font-medium">Account</th>
            <th scope="col" className="py-2 pr-3 font-medium">Status</th>
            <th scope="col" className="py-2 font-medium">What is needed</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line-subtle">
          {rows.map((r) => {
            const Icon = ICONS[r.status] ?? Clock;
            return (
              <tr key={r.account_id}>
                <th scope="row" className="py-2 pr-3 font-normal">
                  {r.name}
                  {r.last4 ? <>{" "}<MaskedNumber accountId={r.account_id} last4={r.last4} compact /></> : null}
                </th>
                <td className="py-2 pr-3">
                  <span className="inline-flex items-center gap-1">
                    <Icon aria-hidden="true" className="size-4" />
                    {WORDS[r.status] ?? r.status}
                  </span>
                </td>
                <td className="py-2">
                  {r.import_id ? (
                    <Link className="underline" href={`/imports/${r.import_id}`}>
                      {r.review_reasons?.length ? r.review_reasons.map((x) => REASON_WORDS[x] ?? x).join(", ") : "Open"}
                    </Link>
                  ) : r.status === "missing" ? (
                    "Add this month's statement"
                  ) : (
                    "Nothing"
                  )}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </section>
  );
}
