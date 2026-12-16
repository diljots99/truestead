"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";

/** POST to a card endpoint and refresh the page; returns what went wrong, or null. */
function useCardPost(path: "cycle" | "emi-plans", accountId: string, fallback: string) {
  const router = useRouter();
  const key = useRef(newIdempotencyKey());
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function post(body: unknown): Promise<boolean> {
    setProblem(null);
    setBusy(true);
    const { error } = await api.POST(
      `/cards/{accountId}/${path}` as never,
      {
        params: { path: { accountId }, header: { "Idempotency-Key": key.current } },
        headers: { "X-CSRFToken": csrfToken() },
        body,
      } as never,
    );
    setBusy(false);
    if (error) {
      setProblem(problemText(error, fallback));
      return false;
    }
    key.current = newIdempotencyKey();
    router.refresh();
    return true;
  }

  return { post, problem, setProblem, busy };
}

const rupees = (amount: string) => ({ amount, currency: "INR" });

/** "Add an EMI plan": what the bank agreed, from when, for how long. */
export function EmiAddForm({ accountId }: { accountId: string }) {
  const { post, problem, setProblem, busy } = useCardPost("emi-plans", accountId, "Couldn't add the plan. Try again in a moment.");
  const [open, setOpen] = useState(false);
  const [principal, setPrincipal] = useState("");
  const [start, setStart] = useState("");
  const [months, setMonths] = useState("");
  const [monthly, setMonthly] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    const amount = parseAmountInput(principal);
    const instalment = monthly.trim() ? parseAmountInput(monthly) : null;
    if (!amount || !start || !/^\d{1,3}$/.test(months) || Number(months) < 1 || (monthly.trim() && !instalment)) {
      setProblem("Enter the amount, the start date and the number of months. The monthly amount is optional.");
      return;
    }
    const done = await post({
      principal: rupees(amount),
      start_date: start,
      tenure_months: Number(months),
      instalment_amount: instalment ? rupees(instalment) : null,
    });
    if (done) {
      setOpen(false);
      setPrincipal("");
      setStart("");
      setMonths("");
      setMonthly("");
    }
  }

  if (!open) return <Button onClick={() => setOpen(true)}>Add an EMI plan</Button>;
  return (
    <form onSubmit={submit} noValidate aria-label="Add an EMI plan" className="max-w-reading space-y-3 rounded-card border border-line-subtle bg-surface p-4">
      <Input label="Amount (₹)" inputMode="decimal" value={principal} onChange={(e) => setPrincipal(e.target.value)} />
      <Input label="Started on" type="date" value={start} onChange={(e) => setStart(e.target.value)} />
      <Input label="Months" inputMode="numeric" value={months} onChange={(e) => setMonths(e.target.value)} />
      <Input label="Monthly (₹)" inputMode="decimal" value={monthly} onChange={(e) => setMonthly(e.target.value)} />
      {problem ? (
        <Alert tone="danger" title="Not added yet" live>
          {problem}
        </Alert>
      ) : null}
      <div className="flex gap-2">
        <Button type="submit" loading={busy}>
          Add
        </Button>
        <Button variant="ghost" onClick={() => setOpen(false)}>
          Cancel
        </Button>
      </div>
    </form>
  );
}

/** Statement day and due days, saved as a new billing cycle from today. */
export function CycleForm({
  accountId,
  today,
  initial,
}: {
  accountId: string;
  today: string;
  initial: { statementDay: number; dueDays: number; monthlyRate: string | null } | null;
}) {
  const { post, problem, setProblem, busy } = useCardPost("cycle", accountId, "Couldn't save the billing cycle. Try again in a moment.");
  const [statementDay, setStatementDay] = useState(initial ? String(initial.statementDay) : "");
  const [dueDays, setDueDays] = useState(initial ? String(initial.dueDays) : "");
  const [rate, setRate] = useState(initial?.monthlyRate ?? "");
  const [saved, setSaved] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setSaved(false);
    const day = Number(statementDay);
    const due = Number(dueDays);
    if (!Number.isInteger(day) || day < 1 || day > 31 || !Number.isInteger(due) || due < 1 || due > 60) {
      setProblem("Enter a statement day from 1 to 31 and a due day from 1 to 60 days after it.");
      return;
    }
    const done = await post({
      effective_from: today,
      statement_day: day,
      due_days: due,
      monthly_rate: rate.trim() || null,
    });
    setSaved(done);
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Billing cycle" className="max-w-reading space-y-3 rounded-card border border-line-subtle bg-surface p-4">
      <Input label="Statement day" type="number" value={statementDay} onChange={(e) => setStatementDay(e.target.value)} />
      <Input label="Due day" hint="Days after the statement day." type="number" value={dueDays} onChange={(e) => setDueDays(e.target.value)} />
      <Input label="Interest a month (%, optional)" inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} />
      {problem ? (
        <Alert tone="danger" title="Not saved yet" live>
          {problem}
        </Alert>
      ) : null}
      {saved ? <Alert tone="success" title="Saved." live /> : null}
      <Button type="submit" loading={busy}>
        Save
      </Button>
    </form>
  );
}
