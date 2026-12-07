import { Money } from "@/components/Money";
import type { ApiMoney } from "@/lib/format/money";

export interface AccountSummary {
  balance_share: ApiMoney | null;
  free_balance: ApiMoney | null;
  over_earmarked: boolean;
  over_earmark_amount: ApiMoney | null;
}

/** What is left of the caller's share of an account after earmarks (Unknown stays Unknown). */
export function FreeBalanceNote({ summary }: { summary: AccountSummary }) {
  if (summary.balance_share === null || summary.free_balance === null) {
    return (
      <p className="text-sm text-fg-secondary">
        Free balance: <Money value={null} />. This account&apos;s balance isn&apos;t known yet.
      </p>
    );
  }
  return (
    <p className="text-sm text-fg-secondary">
      Your share <Money value={summary.balance_share} />, free to use <Money value={summary.free_balance} />.
      {summary.over_earmarked ? (
        <>
          {" "}
          Earmarks are more than your share by <Money value={summary.over_earmark_amount} />. The lowest-priority goals count less
          until you change an earmark or add money.
        </>
      ) : null}
    </p>
  );
}
