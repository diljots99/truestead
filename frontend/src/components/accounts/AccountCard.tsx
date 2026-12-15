import { UserRound } from "lucide-react";
import Link from "next/link";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { Money } from "@/components/Money";
import type { components } from "@/lib/api/schema";
import { natureWords, typeLabel } from "@/lib/accounts";

type Account = components["schemas"]["FinancialAccount"];

/**
 * One account in a list: its name, institution, masked number, balance and "my share". Built from
 * Money, MaskedNumber and a badge: no new visual pattern (F02 research R16).
 */
export function AccountCard({ account, basis }: { account: Account; basis: "responsibility" | "legal" }) {
  const unknown = account.balance_status === "Unknown";
  return (
    <article className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
      <div className="flex flex-wrap items-start gap-x-3 gap-y-1">
        <div className="min-w-0 flex-1">
          <h3 className="font-medium">
            <Link href={`/accounts/${account.id}`} className="underline hover:text-fg-link-hover">
              {account.nickname}
            </Link>
          </h3>
          <p className="text-sm text-fg-secondary">
            {typeLabel(account.type)}
            {account.institution ? ` · ${account.institution.name}` : ""} ·{" "}
            <MaskedNumber accountId={account.id} last4={account.last4} hasFullNumber={Boolean(account.has_full_number)} canReveal={false} compact />
          </p>
        </div>
        <div className="text-right">
          <p className="text-xs text-fg-muted">{natureWords(account.nature)}</p>
          <p className="text-lg">
            <Money value={account.balance ?? null} />
          </p>
        </div>
      </div>
      {unknown ? (
        <p className="text-sm text-fg-secondary">
          The opening balance isn&apos;t known yet, so this balance shows as Unknown and is left out of totals.
        </p>
      ) : (
        <p className="text-sm text-fg-secondary">
          Your share ({basis === "legal" ? "by name" : "who pays"}): <Money value={account.my_share ?? null} />
          {account.my_pct ? ` (${account.my_pct}%)` : ""}
        </p>
      )}
      {account.held_by_others ? (
        <p className="inline-flex items-center gap-1 rounded-badge border border-line-subtle px-2 text-xs">
          <UserRound aria-hidden="true" className="size-3.5" />
          Held in someone else&apos;s name
        </p>
      ) : null}
      {account.warnings && account.warnings.length > 0 ? (
        <p className="text-sm text-warning-fg">This may be a duplicate of another account.</p>
      ) : null}
    </article>
  );
}

/** New design: the prototype's account tile. The whole tile opens the account; the figure is the balance. */
export function AccountTile({ account }: { account: Account }) {
  return (
    <Link
      href={`/accounts/${account.id}`}
      className="block space-y-1 rounded-card border border-line-subtle bg-surface p-4 hover:bg-surface-sunken"
    >
      <span className="block text-base font-semibold">{account.nickname}</span>
      <span className="block font-serif text-3xl font-semibold">
        <Money value={account.balance ?? null} reason={account.balance_status === "Unknown" ? "opening balance not known" : undefined} />
      </span>
      <span className="block text-sm text-fg-secondary">
        {typeLabel(account.type)} ·{" "}
        <MaskedNumber accountId={account.id} last4={account.last4} hasFullNumber={Boolean(account.has_full_number)} canReveal={false} compact />
        {account.institution ? ` · ${account.institution.name}` : ""}
      </span>
      {account.held_by_others ? <span className="block text-xs text-fg-secondary">Held in someone else&apos;s name</span> : null}
      {account.warnings && account.warnings.length > 0 ? (
        <span className="block text-sm text-warning-fg">This may be a duplicate of another account.</span>
      ) : null}
    </Link>
  );
}
