"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, type ReactNode, useRef, useState } from "react";

import type { InstitutionOption } from "@/components/accounts/AccountForm";
import { DepositForm, type Option } from "@/components/accounts/DepositTerms";
import type { PersonOption } from "@/components/accounts/ShareEditor";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { FIELD } from "@/components/ui/field";
import { Input } from "@/components/ui/Input";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { TYPE_LABEL, TYPE_ORDER } from "@/lib/accounts";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";

const OTHER = "__other";
const DEPOSITS = ["fixed_deposit", "recurring_deposit"]; // opened with their own terms

function Pick({ label, value, onChange, children }: { label: string; value: string; onChange: (v: string) => void; children: ReactNode }) {
  return (
    <label className="grid gap-1 text-sm font-medium">
      {label}
      <select className={FIELD} value={value} onChange={(e) => onChange(e.target.value)}>
        {children}
      </select>
    </label>
  );
}

/** Each person alone, then the owner with each other person in equal halves (changed later under Details). */
function holderChoices(people: PersonOption[], ownerId: string) {
  const owner = people.find((p) => p.id === ownerId);
  const alone = people.map((p) => ({ value: p.id, label: p.display_name, ids: [p.id] }));
  const together = owner
    ? people.filter((p) => p.id !== ownerId).map((p) => ({ value: `${ownerId}+${p.id}`, label: `${owner.display_name} and ${p.display_name}`, ids: [ownerId, p.id] }))
    : [];
  return [...alone, ...together];
}

/** The prototype's single "Add the account" form; a deposit swaps in its own terms. */
export function NewAccountForm({
  institutions,
  people,
  ownerPersonId,
  linkable,
  today,
}: {
  institutions: InstitutionOption[];
  people: PersonOption[];
  ownerPersonId: string;
  linkable: Option[];
  today: string;
}) {
  const router = useRouter();
  const key = useRef(newIdempotencyKey());
  const choices = holderChoices(people, ownerPersonId);
  const [what, setWhat] = useState("account");
  const [type, setType] = useState("savings");
  const [institution, setInstitution] = useState("");
  const [newName, setNewName] = useState("");
  const [nickname, setNickname] = useState("");
  const [last4, setLast4] = useState("");
  const [openDate, setOpenDate] = useState(today);
  const [limit, setLimit] = useState("");
  const [balance, setBalance] = useState("");
  const [holder, setHolder] = useState(ownerPersonId);
  const [problem, setProblem] = useState<string | null>(null);
  const [duplicates, setDuplicates] = useState<string[] | null>(null);
  const [busy, setBusy] = useState(false);

  const isCard = type === "credit_card";
  const needsBank = type !== "cash_wallet";

  function wrong(): string | null {
    if (!nickname.trim()) return "Give the account a nickname, like “HDFC Savings”.";
    if (needsBank && !institution) return "Choose the bank or institution.";
    if (needsBank && institution === OTHER && !newName.trim()) return "Enter the institution's name.";
    if (last4.trim() && !/^\d{4}$/.test(last4.trim())) return "Enter exactly the last 4 digits. The full number is never needed here.";
    if (isCard && !parseAmountInput(limit)) return "Enter the card's credit limit, like 1,50,000.";
    if (balance.trim() && !parseAmountInput(balance)) return "Enter the balance like 25,000, or leave it blank if you don't know.";
    if (!choices.some((c) => c.value === holder)) return "Choose who holds it.";
    return null;
  }

  async function save(confirmed: boolean) {
    const message = wrong();
    setProblem(message);
    if (message) return;
    setBusy(true);
    const bank = needsBank && institution !== OTHER ? { institution_code: institution } : {};
    const number = last4.trim() ? { last4: last4.trim() } : {};
    if (!confirmed) {
      const found = await api.POST("/financial-accounts/duplicate-check", {
        headers: { "X-CSRFToken": csrfToken() },
        body: { type: type as "savings", ...bank, ...number },
      });
      if (found.data && found.data.length > 0) {
        setDuplicates(found.data.map((d) => d.nickname));
        setBusy(false);
        return;
      }
    }
    const ids = choices.find((c) => c.value === holder)!.ids;
    const share = ids.length === 1 ? "100" : "50";
    const amount = balance.trim() ? parseAmountInput(balance) : null;
    const { data, error } = await api.POST("/financial-accounts", {
      params: { header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        type: type as "savings",
        nickname: nickname.trim(),
        currency: "INR",
        open_date: openDate,
        holders: ids.map((id) => ({ person_id: id, legal_pct: share, responsibility_pct: share })),
        ...bank,
        ...(needsBank && institution === OTHER ? { new_institution_name: newName.trim() } : {}),
        ...number,
        opening_balance: amount ? { amount, currency: "INR" } : null,
        ...(isCard ? { credit_limit: { amount: parseAmountInput(limit)!, currency: "INR" } } : {}),
      },
    });
    setBusy(false);
    if (error || !data) {
      setDuplicates(null);
      setProblem(problemText(error, "Couldn't add the account. Check your connection and try again."));
      return;
    }
    router.push(`/accounts/${data.id}`);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void save(false);
  }

  const whatToAdd = (
    <Pick label="What to add" value={what} onChange={setWhat}>
      <option value="account">An account</option>
      <option value="deposit">A fixed or recurring deposit</option>
    </Pick>
  );

  if (what === "deposit") {
    return (
      <div className="max-w-reading space-y-3">
        {whatToAdd}
        <DepositForm institutions={institutions} people={people} ownerPersonId={ownerPersonId} linkable={linkable} today={today} />
      </div>
    );
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Add the account" className="max-w-reading space-y-3 rounded-card border border-line-subtle bg-surface p-4">
      {whatToAdd}
      <Pick label="Type of account" value={type} onChange={setType}>
        {TYPE_ORDER.filter((t) => !DEPOSITS.includes(t)).map((t) => (
          <option key={t} value={t}>
            {TYPE_LABEL[t]}
          </option>
        ))}
      </Pick>
      {needsBank ? (
        <Pick label="Bank or institution" value={institution} onChange={setInstitution}>
          <option value="">Choose one</option>
          {institutions.map((i) => (
            <option key={i.code} value={i.code}>
              {i.name}
            </option>
          ))}
          <option value={OTHER}>Other (not in the list)</option>
        </Pick>
      ) : null}
      {needsBank && institution === OTHER ? <Input label="Institution name" value={newName} onChange={(e) => setNewName(e.target.value)} /> : null}
      <Input label="Nickname" value={nickname} maxLength={80} onChange={(e) => setNickname(e.target.value)} />
      <Input label="Account number (last 4)" inputMode="numeric" autoComplete="off" value={last4} onChange={(e) => setLast4(e.target.value)} />
      <Input label="Opened on" type="date" max={today} value={openDate} onChange={(e) => setOpenDate(e.target.value)} />
      {isCard ? <Input label="Credit limit (₹, cards)" inputMode="decimal" value={limit} onChange={(e) => setLimit(e.target.value)} /> : null}
      <Input
        label={isCard ? "Amount owed on the opening date (₹)" : "Balance on the opening date (₹)"}
        hint="Leave blank if you don't know. It then shows as Unknown and is left out of totals."
        inputMode="decimal"
        value={balance}
        onChange={(e) => setBalance(e.target.value)}
      />
      <Pick label="Who holds it" value={holder} onChange={setHolder}>
        {choices.map((c) => (
          <option key={c.value} value={c.value}>
            {c.label}
          </option>
        ))}
      </Pick>
      {problem ? (
        <Alert tone="danger" title="Not added yet" live>
          {problem}
        </Alert>
      ) : null}
      {duplicates ? (
        <Alert tone="warning" title="You may already have this account" live>
          <p>We found {duplicates.join(", ")} with the same bank and number. Add this one anyway?</p>
          <div className="mt-2 flex gap-2">
            <Button onClick={() => void save(true)}>Add anyway</Button>
            <Button variant="secondary" onClick={() => setDuplicates(null)}>
              Go back
            </Button>
          </div>
        </Alert>
      ) : null}
      <Button type="submit" loading={busy}>
        Add the account
      </Button>
    </form>
  );
}
