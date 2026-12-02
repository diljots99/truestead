"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { type PersonOption, type ShareRow, ShareEditor, sharesComplete, toApiShares } from "@/components/accounts/ShareEditor";
import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";
import { displayDate } from "@/lib/dates";
import { parseAmountInput } from "@/lib/format/money";

type Deposit = components["schemas"]["Deposit"];

export interface Option {
  id: string;
  name: string;
}

const COMPOUNDING = [
  ["quarterly", "Quarterly"],
  ["monthly", "Monthly"],
  ["half_yearly", "Half-yearly"],
  ["yearly", "Yearly"],
  ["simple", "Simple interest"],
] as const;
const PAYOUT = [
  ["cumulative", "Added to the deposit (cumulative)"],
  ["monthly", "Paid every month"],
  ["quarterly", "Paid every quarter"],
  ["half_yearly", "Paid every six months"],
  ["yearly", "Paid every year"],
  ["on_maturity", "Paid at maturity"],
] as const;
const RENEW = [
  ["none", "Don't renew"],
  ["principal", "Renew the principal"],
  ["principal_and_interest", "Renew the principal and interest"],
] as const;
const RATE = /^\d{1,3}(\.\d{1,4})?$/;

/** An amount above zero, as an exact decimal string, or null. */
function positive(text: string): string | null {
  const parsed = parseAmountInput(text);
  return parsed && parsed !== "0.00" ? parsed : null;
}

function Field({ id, label, children }: { id: string; label: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1">
      <label htmlFor={id} className="block text-sm font-medium">
        {label}
      </label>
      {children}
    </div>
  );
}

// ------------------------------------------------------------------ opening a deposit

/** Open a fixed or recurring deposit: its terms, who holds it, and the account that funds it. */
export function DepositForm({
  institutions,
  people,
  ownerPersonId,
  linkable,
  today,
}: {
  institutions: { code: string; name: string }[];
  people: PersonOption[];
  ownerPersonId: string;
  linkable: Option[];
  today: string;
}) {
  const router = useRouter();
  const [kind, setKind] = useState<"fd" | "rd">("fd");
  const [nickname, setNickname] = useState("");
  const [institution, setInstitution] = useState("");
  const [existing, setExisting] = useState(false);
  const [amount, setAmount] = useState("");
  const [existingBalance, setExistingBalance] = useState("");
  const [rate, setRate] = useState("");
  const [compounding, setCompounding] = useState("quarterly");
  const [payout, setPayout] = useState("cumulative");
  const [start, setStart] = useState(today);
  const [months, setMonths] = useState("");
  const [days, setDays] = useState("");
  const [maturity, setMaturity] = useState("");
  const [linked, setLinked] = useState("");
  const [renew, setRenew] = useState("none");
  const [rows, setRows] = useState<ShareRow[]>([{ personId: ownerPersonId, legal: "100", responsibility: "100", linked: true }]);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  function check(): string | null {
    if (!nickname.trim()) return "Give the deposit a nickname, like “HDFC FD”.";
    if (!institution) return "Choose the bank.";
    if (!positive(amount)) return kind === "fd" ? "Enter the amount deposited, like 1,00,000." : "Enter the monthly instalment, like 5,000.";
    if (existing && !positive(existingBalance)) return "Enter what the deposit holds today.";
    if (!RATE.test(rate.trim()) || Number(rate) <= 0) return "Enter the interest rate a year, like 7 or 6.75.";
    if (!months.trim() && !days.trim() && !maturity) return "Enter the tenure in months or days, or the maturity date.";
    if (!linked) return "Choose the account that funds it and receives the money back.";
    if (!sharesComplete(rows)) return "Each column of shares must add up to 100%, with each person chosen once.";
    return null;
  }

  async function submit() {
    const message = check();
    setProblem(message);
    if (message) return;
    setBusy(true);
    const value = positive(amount) as string;
    const balance = positive(existingBalance);
    const { data, error } = await api.POST("/deposits", {
      params: { header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        kind,
        nickname: nickname.trim(),
        institution_code: institution,
        holders: toApiShares(rows),
        existing: kind === "fd" && existing,
        ...(kind === "fd" && existing && balance ? { existing_balance: { amount: balance, currency: "INR" } } : {}),
        terms: {
          ...(kind === "fd" ? { principal: { amount: value, currency: "INR" } } : { instalment: { amount: value, currency: "INR" } }),
          rate_pct: rate.trim(),
          compounding: compounding as "quarterly",
          payout: (kind === "rd" ? "cumulative" : payout) as "cumulative",
          start_date: start,
          ...(months.trim() ? { tenure_months: Number(months) } : {}),
          ...(days.trim() ? { tenure_days: Number(days) } : {}),
          ...(maturity ? { maturity_date: maturity } : {}),
          linked_account_id: linked,
          auto_renew: renew as "none",
        },
      },
    });
    setBusy(false);
    if (error || !data) {
      setProblem(problemText(error, "Couldn't add the deposit. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    router.push(`/accounts/${data.account.id}`);
  }

  return (
    <form
      noValidate
      className="max-w-reading space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      {problem ? (
        <Alert tone="danger" title="Not added yet" live>
          {problem}
        </Alert>
      ) : null}
      <fieldset className="space-y-1">
        <legend className="text-sm font-medium">What kind of deposit</legend>
        <div className="flex gap-4">
          {(
            [
              ["fd", "Fixed deposit"],
              ["rd", "Recurring deposit"],
            ] as const
          ).map(([value, label]) => (
            <label key={value} className="flex min-h-10 items-center gap-2">
              <input type="radio" name="kind" checked={kind === value} onChange={() => setKind(value)} />
              {label}
            </label>
          ))}
        </div>
      </fieldset>
      <Field id="dep-nick" label="Nickname">
        <input id="dep-nick" value={nickname} maxLength={80} onChange={(e) => setNickname(e.target.value)} className={FIELD} />
      </Field>
      <Field id="dep-inst" label="Bank">
        <select id="dep-inst" value={institution} onChange={(e) => setInstitution(e.target.value)} className={FIELD}>
          <option value="">Choose one</option>
          {institutions.map((i) => (
            <option key={i.code} value={i.code}>
              {i.name}
            </option>
          ))}
        </select>
      </Field>
      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="dep-amount" label={kind === "fd" ? "Amount deposited" : "Monthly instalment"}>
          <input id="dep-amount" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} className={`${FIELD} tabular text-right`} />
        </Field>
        <Field id="dep-rate" label="Interest rate a year (%)">
          <input id="dep-rate" inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} className={`${FIELD} tabular text-right`} />
        </Field>
        <Field id="dep-comp" label="Interest is compounded">
          <select id="dep-comp" value={compounding} onChange={(e) => setCompounding(e.target.value)} className={FIELD}>
            {COMPOUNDING.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </Field>
        {kind === "fd" ? (
          <Field id="dep-payout" label="Interest is">
            <select id="dep-payout" value={payout} onChange={(e) => setPayout(e.target.value)} className={FIELD}>
              {PAYOUT.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </Field>
        ) : null}
        <Field id="dep-start" label="Starts on">
          <input id="dep-start" type="date" value={start} max={today} onChange={(e) => setStart(e.target.value)} className={FIELD} />
        </Field>
        <Field id="dep-renew" label="When it matures">
          <select id="dep-renew" value={renew} onChange={(e) => setRenew(e.target.value)} className={FIELD}>
            {RENEW.map(([v, l]) => (
              <option key={v} value={v}>
                {l}
              </option>
            ))}
          </select>
        </Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field id="dep-months" label="Tenure: months">
          <input id="dep-months" inputMode="numeric" value={months} onChange={(e) => setMonths(e.target.value)} className={`${FIELD} tabular text-right`} />
        </Field>
        <Field id="dep-days" label="and days">
          <input id="dep-days" inputMode="numeric" value={days} onChange={(e) => setDays(e.target.value)} className={`${FIELD} tabular text-right`} />
        </Field>
        <Field id="dep-maturity" label="or the maturity date">
          <input id="dep-maturity" type="date" value={maturity} onChange={(e) => setMaturity(e.target.value)} className={FIELD} />
        </Field>
      </div>
      <Field id="dep-linked" label="Funded from, and paid back to">
        <select id="dep-linked" value={linked} onChange={(e) => setLinked(e.target.value)} className={FIELD}>
          <option value="">Choose an account</option>
          {linkable.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      </Field>
      {kind === "fd" ? (
        <div className="space-y-2">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={existing} onChange={(e) => setExisting(e.target.checked)} />
            This deposit already exists (opened before I started tracking)
          </label>
          {existing ? (
            <Field id="dep-existing" label="What it holds today">
              <input id="dep-existing" inputMode="decimal" value={existingBalance} onChange={(e) => setExistingBalance(e.target.value)} className={`${FIELD} tabular text-right`} />
            </Field>
          ) : null}
        </div>
      ) : null}
      <div className="space-y-2">
        <h2 className="text-lg font-semibold">Who holds it</h2>
        <ShareEditor people={people} rows={rows} onChange={setRows} />
      </div>
      <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
        {busy ? "Adding…" : "Add deposit"}
      </button>
    </form>
  );
}

// ------------------------------------------------------------------ one deposit

function useCall() {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  async function call(send: () => Promise<{ error?: unknown; data?: unknown }>, fallback: string): Promise<{ data?: unknown } | null> {
    setBusy(true);
    setProblem(null);
    const result = await send();
    setBusy(false);
    if (result.error) {
      setProblem(problemText(result.error, fallback));
      return null;
    }
    router.refresh();
    return result;
  }
  return { busy, problem, setProblem, call };
}

type Panel = "interest" | "close" | "renew" | null;

/**
 * A deposit's terms, its real balance and interest, and its projection. The projection is kept in
 * its own labelled card with the assumptions behind it: it is never part of a balance.
 */
export function DepositDetail({
  deposit,
  linkable,
  today,
  canEdit,
}: {
  deposit: Deposit;
  linkable: Option[];
  today: string;
  canEdit: boolean;
}) {
  const router = useRouter();
  const { busy, problem, setProblem, call } = useCall();
  const [panel, setPanel] = useState<Panel>(null);
  const [date, setDate] = useState(today);
  const [gross, setGross] = useState("");
  const [tds, setTds] = useState("");
  const [payout, setPayout] = useState("");
  const [payoutAccount, setPayoutAccount] = useState("");
  const [renewal, setRenewal] = useState({ principal: "", rate: deposit.terms.rate_pct, months: "12" });
  const t = deposit.terms;
  const maturityDate = t.maturity_date as string;
  const open = deposit.account.state !== "closed";
  const isFd = deposit.account.type === "fixed_deposit";
  const premature = date < maturityDate;

  function show(next: Panel) {
    setPanel(panel === next ? null : next);
    setProblem(null);
  }

  async function credit() {
    const amount = positive(gross);
    const tax = tds.trim() ? parseAmountInput(tds) : "0.00";
    if (!amount || tax === null) {
      setProblem("Enter the interest and any tax deducted as amounts, like 1,750 and 175.");
      return;
    }
    const done = await call(
      () =>
        api.POST("/deposits/{accountId}/interest-credits", {
          params: { path: { accountId: deposit.account.id }, header: { "Idempotency-Key": newIdempotencyKey() } },
          headers: { "X-CSRFToken": csrfToken() },
          body: { date, gross_interest: { amount, currency: "INR" }, tds: { amount: tax, currency: "INR" } },
        }),
      "Couldn't record the interest. Check your connection and try again.",
    );
    if (done) {
      setPanel(null);
      setGross("");
      setTds("");
    }
  }

  async function close() {
    const paid = parseAmountInput(payout);
    const tax = tds.trim() ? parseAmountInput(tds) : "0.00";
    if (paid === null || tax === null) {
      setProblem("Enter what was paid out, and any tax deducted, as amounts.");
      return;
    }
    await call(
      () =>
        api.POST("/deposits/{accountId}/maturity", {
          params: { path: { accountId: deposit.account.id }, header: { "Idempotency-Key": newIdempotencyKey() } },
          headers: { "X-CSRFToken": csrfToken() },
          body: {
            date,
            payout: { amount: paid, currency: "INR" },
            tds: { amount: tax, currency: "INR" },
            premature,
            ...(payoutAccount ? { payout_account_id: payoutAccount } : {}),
          },
        }),
      "Couldn't close the deposit. Check your connection and try again.",
    );
  }

  async function renewDeposit() {
    const principal = positive(renewal.principal);
    if (!principal || !RATE.test(renewal.rate.trim()) || !/^\d+$/.test(renewal.months) || Number(renewal.months) < 1) {
      setProblem("Enter the new principal, the rate and the tenure in months.");
      return;
    }
    const done = await call(
      () =>
        api.POST("/deposits/{accountId}/renewal", {
          params: { path: { accountId: deposit.account.id }, header: { "Idempotency-Key": newIdempotencyKey() } },
          headers: { "X-CSRFToken": csrfToken() },
          body: {
            date,
            terms: {
              principal: { amount: principal, currency: "INR" },
              rate_pct: renewal.rate.trim(),
              compounding: t.compounding,
              payout: t.payout,
              start_date: date,
              tenure_months: Number(renewal.months),
              linked_account_id: t.linked_account_id,
              auto_renew: t.auto_renew,
            },
          },
        }),
      "Couldn't renew the deposit. Check your connection and try again.",
    );
    const next = (done?.data as Deposit | undefined)?.account.id;
    if (next) router.push(`/accounts/${next}`);
  }

  const p = deposit.projection;
  return (
    <section aria-labelledby="deposit-heading" className="space-y-4">
      <h2 id="deposit-heading" className="text-lg font-semibold">
        {isFd ? "Fixed deposit" : "Recurring deposit"}
      </h2>
      <dl className="grid gap-x-6 gap-y-1 text-sm sm:grid-cols-2">
        <div>
          <dt className="text-fg-secondary">{isFd ? "Amount deposited" : "Monthly instalment"}</dt>
          <dd>
            <Money value={isFd ? t.principal : t.instalment} />
          </dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Interest rate</dt>
          <dd>{t.rate_pct}% a year</dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Started</dt>
          <dd>{displayDate(t.start_date)}</dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Matures</dt>
          <dd>{displayDate(maturityDate)}</dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Interest credited so far</dt>
          <dd>
            <Money value={deposit.interest_credited_to_date} />
          </dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Tax deducted so far</dt>
          <dd>
            <Money value={deposit.tds_to_date} />
          </dd>
        </div>
      </dl>
      <div className="rounded-card border border-dashed border-line-input bg-surface-sunken p-4">
        <p className="text-sm font-semibold uppercase tracking-wide text-fg-secondary">{p.label}</p>
        <p className="text-xl">
          <Money value={p.maturity_amount} /> <span className="text-base text-fg-secondary">on {displayDate(p.maturity_date)}</span>
        </p>
        <p className="text-sm text-fg-secondary">
          Assumes {p.rate_pct}% a year, {p.compounding.replace("_", "-")} compounding. {p.method}. This is an estimate, not part of your
          balance.
        </p>
      </div>
      {problem ? (
        <Alert tone="danger" title="Not done" live>
          {problem}
        </Alert>
      ) : null}
      {canEdit && open ? (
        <div className="space-y-3">
          <div className="flex flex-wrap gap-2">
            <button type="button" className={BUTTON_SECONDARY} aria-expanded={panel === "interest"} onClick={() => show("interest")}>
              Record interest
            </button>
            <button type="button" className={BUTTON_SECONDARY} aria-expanded={panel === "close"} onClick={() => show("close")}>
              Mature or close early
            </button>
            {isFd ? (
              <button type="button" className={BUTTON_SECONDARY} aria-expanded={panel === "renew"} onClick={() => show("renew")}>
                Renew
              </button>
            ) : null}
          </div>
          {panel ? (
            <div className="space-y-3 rounded-card border border-line-subtle p-4">
              <Field id="dep-date" label="Date">
                <input id="dep-date" type="date" value={date} max={today} onChange={(e) => setDate(e.target.value)} className={FIELD} />
              </Field>
              {panel === "interest" ? (
                <>
                  <Field id="dep-gross" label="Interest paid">
                    <input id="dep-gross" inputMode="decimal" value={gross} onChange={(e) => setGross(e.target.value)} className={`${FIELD} tabular text-right`} />
                  </Field>
                  <Field id="dep-tds" label="Tax deducted (optional)">
                    <input id="dep-tds" inputMode="decimal" value={tds} onChange={(e) => setTds(e.target.value)} className={`${FIELD} tabular text-right`} />
                  </Field>
                  <button type="button" disabled={busy} className={BUTTON_PRIMARY} onClick={() => void credit()}>
                    Record interest
                  </button>
                </>
              ) : null}
              {panel === "close" ? (
                <>
                  <p className="text-sm text-fg-secondary">
                    {premature ? "This is before the maturity date, so it is recorded as a premature closure." : "This is at or after maturity."}
                  </p>
                  <Field id="dep-payout" label="Amount paid out">
                    <input id="dep-payout" inputMode="decimal" value={payout} onChange={(e) => setPayout(e.target.value)} className={`${FIELD} tabular text-right`} />
                  </Field>
                  <Field id="dep-tds" label="Tax deducted (optional)">
                    <input id="dep-tds" inputMode="decimal" value={tds} onChange={(e) => setTds(e.target.value)} className={`${FIELD} tabular text-right`} />
                  </Field>
                  <Field id="dep-to" label="Paid into">
                    <select id="dep-to" value={payoutAccount} onChange={(e) => setPayoutAccount(e.target.value)} className={FIELD}>
                      <option value="">The linked account</option>
                      {linkable.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.name}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <button type="button" disabled={busy} className={BUTTON_PRIMARY} onClick={() => void close()}>
                    {premature ? "Close early" : "Record maturity"}
                  </button>
                </>
              ) : null}
              {panel === "renew" ? (
                <>
                  <Field id="dep-newp" label="New principal">
                    <input id="dep-newp" inputMode="decimal" value={renewal.principal} onChange={(e) => setRenewal({ ...renewal, principal: e.target.value })} className={`${FIELD} tabular text-right`} />
                  </Field>
                  <Field id="dep-newr" label="New interest rate (%)">
                    <input id="dep-newr" inputMode="decimal" value={renewal.rate} onChange={(e) => setRenewal({ ...renewal, rate: e.target.value })} className={`${FIELD} tabular text-right`} />
                  </Field>
                  <Field id="dep-newm" label="New tenure (months)">
                    <input id="dep-newm" inputMode="numeric" value={renewal.months} onChange={(e) => setRenewal({ ...renewal, months: e.target.value })} className={`${FIELD} tabular text-right`} />
                  </Field>
                  <button type="button" disabled={busy} className={BUTTON_PRIMARY} onClick={() => void renewDeposit()}>
                    Renew deposit
                  </button>
                </>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}
    </section>
  );
}
