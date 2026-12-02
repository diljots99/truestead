"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { ShareEditor, sharesComplete, toApiShares, type PersonOption, type ShareRow } from "@/components/accounts/ShareEditor";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { NETWORKS, TYPE_LABEL, TYPE_ORDER } from "@/lib/accounts";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";

export interface InstitutionOption {
  code: string;
  name: string;
}

type Step = 1 | 2 | 3;
const STEPS: Record<Step, string> = { 1: "What and where", 2: "Who holds it", 3: "Opening balance" };
const OTHER = "__other";
const DEPOSITS = ["fixed_deposit", "recurring_deposit"]; // opened with their own form

/** Add an account in three steps: what and where, who holds it, and its opening balance. */
export function AccountForm({
  institutions,
  people,
  ownerPersonId,
  today,
}: {
  institutions: InstitutionOption[];
  people: PersonOption[];
  ownerPersonId: string;
  today: string;
}) {
  const router = useRouter();
  const [step, setStep] = useState<Step>(1);
  const [type, setType] = useState("savings");
  const [institution, setInstitution] = useState("");
  const [newInstitution, setNewInstitution] = useState("");
  const [nickname, setNickname] = useState("");
  const [number, setNumber] = useState("");
  const [currency, setCurrency] = useState("INR");
  const [openDate, setOpenDate] = useState(today);
  const [rows, setRows] = useState<ShareRow[]>([{ personId: ownerPersonId, legal: "100", responsibility: "100", linked: true }]);
  const [known, setKnown] = useState(true);
  const [amountText, setAmountText] = useState("");
  const [limitText, setLimitText] = useState("");
  const [network, setNetwork] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [duplicates, setDuplicates] = useState<{ id: string; nickname: string }[] | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  const isCard = type === "credit_card";
  const needsInstitution = type !== "cash_wallet";
  const isLast4 = /^\d{4}$/.test(number.trim());

  function checkStep(): string | null {
    if (step === 1) {
      if (!nickname.trim()) return "Give the account a nickname, like “HDFC Savings”.";
      if (needsInstitution && !institution) return "Choose the bank or institution.";
      if (institution === OTHER && !newInstitution.trim()) return "Enter the institution's name.";
      if (number.trim() && !isLast4 && !/^[0-9A-Za-z -]{5,34}$/.test(number.trim())) {
        return "Enter the last 4 digits, or the full number (letters and digits only).";
      }
      if (isCard && !parseAmountInput(limitText)) return "Enter the card's credit limit, like 1,50,000.";
    }
    if (step === 2 && !sharesComplete(rows)) {
      return "Each column of shares must add up to 100%, with each person chosen once.";
    }
    if (step === 3 && known && !parseAmountInput(amountText)) {
      return isCard ? "Enter the amount owed, like 8,000, or tick “I don't know”." : "Enter the balance, like 25,000, or tick “I don't know”.";
    }
    return null;
  }

  function next() {
    const message = checkStep();
    setProblem(message);
    if (!message) setStep((s) => (s + 1) as Step);
  }

  function body() {
    const amount = known ? parseAmountInput(amountText) : null;
    const limit = isCard ? parseAmountInput(limitText) : null;
    return {
      type: type as "savings",
      nickname: nickname.trim(),
      currency,
      open_date: openDate,
      holders: toApiShares(rows),
      ...(institution && institution !== OTHER ? { institution_code: institution } : {}),
      ...(institution === OTHER ? { new_institution_name: newInstitution.trim() } : {}),
      ...(number.trim() ? (isLast4 ? { last4: number.trim() } : { account_number: number.trim() }) : {}),
      opening_balance: amount ? { amount, currency } : null,
      ...(limit ? { credit_limit: { amount: limit, currency } } : {}),
      ...(isCard && network ? { card_network: network as "visa" } : {}),
    };
  }

  async function submit(confirmed: boolean) {
    const message = checkStep();
    setProblem(message);
    if (message) return;
    setBusy(true);
    if (!confirmed) {
      const found = await api.POST("/financial-accounts/duplicate-check", {
        headers: { "X-CSRFToken": csrfToken() },
        body: {
          type: type as "savings",
          ...(institution && institution !== OTHER ? { institution_code: institution } : {}),
          ...(number.trim() ? (isLast4 ? { last4: number.trim() } : { account_number: number.trim() }) : {}),
        },
      });
      if (found.data && found.data.length > 0) {
        setDuplicates(found.data.map((d) => ({ id: d.id, nickname: d.nickname })));
        setBusy(false);
        return;
      }
    }
    const { data, error } = await api.POST("/financial-accounts", {
      params: { header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: body(),
    });
    setBusy(false);
    if (error || !data) {
      setProblem(problemText(error, "Couldn't add the account. Check your connection and try again."));
      setDuplicates(null);
      return;
    }
    key.current = newIdempotencyKey();
    router.push(`/accounts/${data.id}`);
  }

  return (
    <form
      className="max-w-reading space-y-6"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        if (step < 3) next();
        else void submit(false);
      }}
    >
      <ol className="flex flex-wrap gap-4 text-sm" aria-label="Steps">
        {([1, 2, 3] as Step[]).map((n) => (
          <li key={n} aria-current={n === step ? "step" : undefined} className={n === step ? "font-semibold" : "text-fg-muted"}>
            {n}. {STEPS[n]}
          </li>
        ))}
      </ol>
      {problem ? (
        <Alert tone="danger" title="Not added yet" live>
          {problem}
        </Alert>
      ) : null}

      {step === 1 ? (
        <div className="space-y-4">
          <div className="space-y-1">
            <label htmlFor="acc-type" className="block text-sm font-medium">
              Type of account
            </label>
            <select id="acc-type" value={type} onChange={(e) => setType(e.target.value)} className={FIELD}>
              {TYPE_ORDER.filter((t) => !DEPOSITS.includes(t)).map((t) => (
                <option key={t} value={t}>
                  {TYPE_LABEL[t]}
                </option>
              ))}
            </select>
          </div>
          {needsInstitution ? (
            <div className="space-y-1">
              <label htmlFor="acc-inst" className="block text-sm font-medium">
                Bank or institution
              </label>
              <select id="acc-inst" value={institution} onChange={(e) => setInstitution(e.target.value)} className={FIELD}>
                <option value="">Choose one</option>
                {institutions.map((i) => (
                  <option key={i.code} value={i.code}>
                    {i.name}
                  </option>
                ))}
                <option value={OTHER}>Other (not in the list)</option>
              </select>
            </div>
          ) : null}
          {institution === OTHER ? (
            <div className="space-y-1">
              <label htmlFor="acc-newinst" className="block text-sm font-medium">
                Institution name
              </label>
              <input id="acc-newinst" value={newInstitution} onChange={(e) => setNewInstitution(e.target.value)} className={FIELD} />
            </div>
          ) : null}
          <div className="space-y-1">
            <label htmlFor="acc-nick" className="block text-sm font-medium">
              Nickname
            </label>
            <input id="acc-nick" value={nickname} maxLength={80} onChange={(e) => setNickname(e.target.value)} className={FIELD} />
          </div>
          <div className="space-y-1">
            <label htmlFor="acc-number" className="block text-sm font-medium">
              Account number <span className="font-normal text-fg-muted">(optional)</span>
            </label>
            <input id="acc-number" value={number} autoComplete="off" onChange={(e) => setNumber(e.target.value)} className={`${FIELD} font-mono`} />
            <p className="text-sm text-fg-muted">
              Enter just the last 4 digits, or the full number. It is stored encrypted and only the last 4 are ever shown.
            </p>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1">
              <label htmlFor="acc-currency" className="block text-sm font-medium">
                Currency
              </label>
              <input id="acc-currency" value={currency} maxLength={3} onChange={(e) => setCurrency(e.target.value.toUpperCase())} className={FIELD} />
            </div>
            <div className="space-y-1">
              <label htmlFor="acc-open" className="block text-sm font-medium">
                Opened on
              </label>
              <input id="acc-open" type="date" value={openDate} max={today} onChange={(e) => setOpenDate(e.target.value)} className={FIELD} />
            </div>
          </div>
          {isCard ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <div className="space-y-1">
                <label htmlFor="acc-limit" className="block text-sm font-medium">
                  Credit limit
                </label>
                <input id="acc-limit" inputMode="decimal" value={limitText} onChange={(e) => setLimitText(e.target.value)} className={`${FIELD} tabular text-right`} />
              </div>
              <div className="space-y-1">
                <label htmlFor="acc-network" className="block text-sm font-medium">
                  Card network <span className="font-normal text-fg-muted">(optional)</span>
                </label>
                <select id="acc-network" value={network} onChange={(e) => setNetwork(e.target.value)} className={FIELD}>
                  <option value="">Not sure</option>
                  {NETWORKS.map((n) => (
                    <option key={n} value={n}>
                      {n}
                    </option>
                  ))}
                </select>
              </div>
            </div>
          ) : null}
        </div>
      ) : null}

      {step === 2 ? (
        <div className="space-y-3">
          <p className="text-fg-secondary">
            Say who the account is in the name of (legal) and who actually pays for it (responsibility). Each
            column must add up to 100%. For your parent&apos;s account that you fund, put them 100% legal and yourself 100% responsible.
          </p>
          <ShareEditor people={people} rows={rows} onChange={setRows} />
        </div>
      ) : null}

      {step === 3 ? (
        <div className="space-y-4">
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={!known} onChange={(e) => setKnown(!e.target.checked)} />I don&apos;t know the opening balance
          </label>
          {known ? (
            <div className="space-y-1">
              <label htmlFor="acc-amount" className="block text-sm font-medium">
                {isCard ? "Amount owed on the opening date" : "Balance on the opening date"}
              </label>
              <input id="acc-amount" inputMode="decimal" value={amountText} onChange={(e) => setAmountText(e.target.value)} className={`${FIELD} tabular text-right`} />
            </div>
          ) : (
            <p className="text-fg-secondary">The balance will show as Unknown until you set it. It is left out of totals, never counted as ₹0.00.</p>
          )}
        </div>
      ) : null}

      {duplicates ? (
        <Alert tone="warning" title="You may already have this account" live>
          <p>
            We found {duplicates.map((d) => d.nickname).join(", ")} with the same bank and number. Add this one anyway?
          </p>
          <div className="mt-2 flex gap-2">
            <button type="button" className={BUTTON_PRIMARY} onClick={() => void submit(true)}>
              Add anyway
            </button>
            <button type="button" className={BUTTON_SECONDARY} onClick={() => setDuplicates(null)}>
              Go back
            </button>
          </div>
        </Alert>
      ) : null}

      <div className="flex flex-wrap gap-3">
        {step > 1 ? (
          <button type="button" className={BUTTON_SECONDARY} onClick={() => { setProblem(null); setStep((s) => (s - 1) as Step); }}>
            Back
          </button>
        ) : null}
        {step < 3 ? (
          <button type="submit" className={BUTTON_PRIMARY}>
            Next
          </button>
        ) : (
          <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
            {busy ? "Adding…" : "Add account"}
          </button>
        )}
      </div>
    </form>
  );
}
