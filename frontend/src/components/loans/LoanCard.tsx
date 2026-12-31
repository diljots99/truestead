import Link from "next/link";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { Money } from "@/components/Money";
import { KIND_LABEL, type LoanView, statusWords } from "@/lib/loans";

/** One loan in the list: what is owed, how sure we are, and who holds it. */
export function LoanCard({ loan }: { loan: LoanView }) {
  return (
    <li className="rounded-card border border-border bg-surface p-4">
      <Link href={`/loans/${loan.id}`} className="font-medium underline">
        {loan.nickname}
      </Link>
      <p className="text-sm text-fg-secondary">
        {KIND_LABEL[loan.kind] ?? loan.kind}
        {loan.last4 ? <>{" · "}<MaskedNumber accountId={loan.financial_account_id} last4={loan.last4} compact /></> : null}
      </p>
      <p className="mt-2">
        {loan.outstanding ? <Money value={loan.outstanding} /> : "Balance unknown"}
        <span className="ml-2 text-sm text-fg-secondary">{statusWords(loan.outstanding_status)}</span>
      </p>
      {loan.held_in_someone_elses_name ? (
        <p className="text-sm text-fg-secondary">Held in someone else&apos;s name</p>
      ) : null}
    </li>
  );
}
