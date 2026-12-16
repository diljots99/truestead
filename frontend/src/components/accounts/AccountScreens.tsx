import Link from "next/link";
import type { ReactNode } from "react";

import { MaskedNumber } from "@/components/accounts/MaskedNumber";
import { Money } from "@/components/Money";
import { KeyValue, LinkButton, ProtoCard, ProtoTable, StatusChip } from "@/components/ui/Page";
import { toAccountRow } from "@/lib/accountTransactions";
import { typeLabel } from "@/lib/accounts";
import type { components } from "@/lib/api/schema";
import { monthLabel } from "@/lib/coverage";
import { displayDate } from "@/lib/dates";

type Account = components["schemas"]["FinancialAccount"];
type Month = components["schemas"]["CoverageMonth"];
type Line = NonNullable<components["schemas"]["AccountTransactionPage"]["results"]>[number];

/** The first day of the month before `today` (YYYY-MM-DD): a check older than this is stale. */
export function staleBefore(today: string): string {
  const [y, m] = today.split("-").map(Number);
  return m === 1 ? `${y - 1}-12-01` : `${y}-${String(m - 1).padStart(2, "0")}-01`;
}

function CheckedBadge({ checked, today }: { checked: string | null | undefined; today: string }) {
  if (!checked) return <StatusChip>Never checked</StatusChip>;
  return <StatusChip tone={checked < staleBefore(today) ? "warning" : "success"}>Checked to {displayDate(checked)}</StatusChip>;
}

/** The names of the people who hold an account, "Asha and Ravi". */
export function holderNames(account: Account): string {
  return (account.current_holders?.shares ?? []).map((s) => s.display_name).join(" and ");
}

/** The prototype's account tile: name, balance, type and number and holder, and how far it is checked. */
export function AccountTileCard({ account, today }: { account: Account; today: string }) {
  const holders = holderNames(account);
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
        {typeLabel(account.type)}{" "}
        {account.last4 ? (
          <MaskedNumber accountId={account.id} last4={account.last4} hasFullNumber={Boolean(account.has_full_number)} canReveal={false} compact />
        ) : null}
        {holders ? ` · ${holders}` : ""}
      </span>
      <span className="block">
        <CheckedBadge checked={account.checked_to} today={today} />
      </span>
      {account.held_by_others ? <span className="block text-xs text-fg-secondary">Held in someone else&apos;s name</span> : null}
      {account.warnings && account.warnings.length > 0 ? (
        <span className="block text-sm text-warning-fg">This may be a duplicate of another account.</span>
      ) : null}
    </Link>
  );
}

/** "← Accounts and debts", the name, type and balance, and the Record button. */
export function AccountHead({ account }: { account: Account }) {
  const owing = account.type === "credit_card";
  return (
    <>
      <p>
        <Link href="/accounts" className="text-sm text-fg-link underline">
          ← Accounts and debts
        </Link>
      </p>
      <header className="flex flex-wrap items-end justify-between gap-3">
        <div className="space-y-1">
          <h1 className="font-serif text-3xl font-semibold">{account.nickname}</h1>
          <p className="text-fg-secondary">
            {typeLabel(account.type)} · {owing ? "you owe" : "balance"}{" "}
            <strong className="tabular">
              <Money value={account.balance ?? null} />
            </strong>
          </p>
          {account.balance_status === "Unknown" ? (
            <p className="text-sm text-fg-secondary">The opening balance isn&apos;t known yet, so this shows as Unknown.</p>
          ) : account.my_share ? (
            <p className="text-sm text-fg-secondary">
              Your share: <Money value={account.my_share} />
              {account.my_pct ? ` (${account.my_pct}%)` : ""}
            </p>
          ) : null}
          {account.held_by_others ? <p className="text-sm text-fg-secondary">Held in someone else&apos;s name.</p> : null}
        </div>
        <LinkButton href="/record" primary>
          Record
        </LinkButton>
      </header>
    </>
  );
}

/** Newest first with the balance after each line; the rest are under Transactions. */
export function AccountLines({
  lines,
  more,
  ledgerAccountId,
  owing,
}: {
  lines: Line[];
  more: boolean;
  ledgerAccountId: string;
  owing: boolean;
}) {
  const rows = lines.map((l) => toAccountRow(l, ledgerAccountId));
  return (
    <div className="space-y-2">
      <ProtoTable
        caption="Newest first, with the balance after each line"
        columns={[
          { h: "Date" },
          { h: "Description" },
          { h: "Category" },
          { h: "Money in", num: true },
          { h: "Money out", num: true },
          { h: owing ? "Owed after" : "Balance after", num: true },
        ]}
        empty="Nothing recorded in this account yet. Transactions appear here once you record or import them."
        rows={rows.map((r) => [
          r.date ? displayDate(r.date) : "No date",
          <Link key="d" href={`/entries/${r.entryId}`} className="text-fg-link underline">
            {r.description}
          </Link>,
          r.category ?? "Needs a category",
          r.debit ? <Money key="i" value={r.debit} /> : "",
          r.credit ? <Money key="o" value={r.credit} /> : "",
          <Money key="b" value={r.balance} reason="opening balance not set" />,
        ])}
      />
      {rows.length > 0 ? (
        <p className="text-sm text-fg-secondary">
          {more ? `Showing the newest ${rows.length}. ` : ""}
          <Link href={`/transactions?account=${ledgerAccountId}`} className="text-fg-link underline">
            See all in Transactions
          </Link>
        </p>
      ) : null}
    </div>
  );
}

const COVER: Record<string, { words: string; tone: "success" | "warning" | "danger" | "info" | "neutral" }> = {
  reconciled: { words: "Checked", tone: "success" },
  received_not_reconciled: { words: "Not reconciled", tone: "info" },
  broken: { words: "Needs attention", tone: "danger" },
  missing: { words: "Missing", tone: "warning" },
  partial: { words: "Partly covered", tone: "warning" },
  not_yet_due: { words: "Not due yet", tone: "neutral" },
};

/** Month by month: whether a statement covers it, and the one thing to do about it. */
export function CoverageTable({ accountId, months, expected }: { accountId: string; months: Month[]; expected: boolean }) {
  if (!expected) return <p className="text-fg-secondary">Statements aren&apos;t expected for this account, so none are marked missing.</p>;
  return (
    <ProtoTable
      caption="Statement coverage"
      columns={[{ h: "Month" }, { h: "Status" }, { h: "Action" }]}
      empty="No months to show yet."
      rows={months
        .filter((m) => m.state !== "not_applicable")
        .map((m) => {
          const cover = COVER[m.state] ?? { words: m.state, tone: "neutral" as const };
          const statement = m.statement_ids?.[0];
          return [
            monthLabel(m.month),
            <StatusChip key="s" tone={cover.tone}>
              {cover.words}
            </StatusChip>,
            statement ? (
              <Link key="a" href={`/accounts/${accountId}/statements/${statement}`} className="text-fg-link underline">
                Open statement<span className="sr-only"> for {monthLabel(m.month)}</span>
              </Link>
            ) : m.state === "missing" || m.state === "partial" ? (
              <Link key="a" href="/imports" className="text-fg-link underline">
                Upload<span className="sr-only"> the statement for {monthLabel(m.month)}</span>
              </Link>
            ) : (
              ""
            ),
          ];
        })}
    />
  );
}

/** "Asha" for one holder; shares are spelled out when there is more than one, or they differ. */
function holderText(account: Account): string {
  const shares = account.current_holders?.shares ?? [];
  if (shares.length === 0) return "Not recorded";
  if (shares.length === 1 && shares[0].legal_pct === shares[0].responsibility_pct) return shares[0].display_name ?? "Not recorded";
  return shares.map((s) => `${s.display_name}: ${s.legal_pct}% by name, ${s.responsibility_pct}% pays`).join("; ");
}

/** The Details tab card: type, number, holder, and how to change who holds it. */
export function AccountFacts({ account, change }: { account: Account; change: ReactNode }) {
  return (
    <ProtoCard title="Details">
      <KeyValue
        rows={[
          ["Type", typeLabel(account.type)],
          [
            "Number",
            account.last4 ? (
              <MaskedNumber key="n" accountId={account.id} last4={account.last4} hasFullNumber={Boolean(account.has_full_number)} canReveal />
            ) : (
              "None"
            ),
          ],
          ["Who holds it", holderText(account)],
          ["Opened", displayDate(account.open_date)],
          ...(account.institution ? ([["Bank", account.institution.name]] as [string, ReactNode][]) : []),
        ]}
      />
      <details>
        <summary className="inline-flex min-h-10 cursor-pointer items-center rounded-control border border-line-input px-3 text-sm font-medium">
          Change who holds it
        </summary>
        <div className="space-y-4 pt-3">{change}</div>
      </details>
    </ProtoCard>
  );
}

/** Earlier and current holders, newest first. */
export function HolderHistory({ history }: { history: components["schemas"]["HoldingVersion"][] }) {
  return (
    <ul className="space-y-3">
      {history.map((v) => (
        <li key={v.id} className="rounded-card border border-line-subtle p-3">
          <p className="text-sm text-fg-secondary">
            From {displayDate(v.effective_from)}
            {v.reason ? `: ${v.reason}` : ""}
          </p>
          <ul className="mt-1 text-sm">
            {v.shares.map((s) => (
              <li key={s.person_id}>
                {s.display_name}: {s.legal_pct}% by name, {s.responsibility_pct}% pays
              </li>
            ))}
          </ul>
        </li>
      ))}
    </ul>
  );
}
