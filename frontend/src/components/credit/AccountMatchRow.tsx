"use client";

import { MatchBadge } from "@/components/credit/MatchBadge";
import { Money } from "@/components/Money";
import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import type { AccountRow } from "@/lib/credit";
import { useSend } from "@/lib/useSend";

/** One account on a report: what it is, what the bureau shows, and what you can do about it. */
export function AccountMatchRow({ account, today }: { account: AccountRow; today: string }) {
  const { send, problem } = useSend();
  const open = account.match_state === "unknown" || account.match_state === "possible_match";
  return (
    <li className="rounded-control border border-line-subtle p-3 text-sm">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-medium">
          {account.lender_name}, {account.bureau_account_type}
          {account.number_masked ? `, ${account.number_masked}` : ""}
        </p>
        <MatchBadge state={account.match_state} />
      </div>
      <p>
        Balance <Money value={account.current_balance} />
        {account.credit_limit ? (
          <>
            , limit <Money value={account.credit_limit} />
          </>
        ) : null}
        {account.bureau_status ? `, ${account.bureau_status}` : ""}
      </p>
      {account.guarantee_note ? <p className="text-fg-secondary">{account.guarantee_note}</p> : null}
      <FormProblem text={problem} />
      {open ? (
        <div className="mt-2 flex flex-wrap gap-2">
          <button
            type="button"
            className={BUTTON_SECONDARY}
            onClick={() => void send("POST", `/credit/report-accounts/${account.id}/expected-absent`)}
          >
            Not expected in my records
          </button>
          <button
            type="button"
            className={BUTTON_SECONDARY}
            onClick={() =>
              void send("POST", `/credit/report-accounts/${account.id}/not-mine`, { raised_on: today })
            }
          >
            This is not mine
          </button>
        </div>
      ) : null}
    </li>
  );
}
