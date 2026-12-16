"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { FIELD } from "@/components/ui/field";
import { Input } from "@/components/ui/Input";
import { csrfToken } from "@/lib/api/client";
import { formatMoney, parseAmountInput } from "@/lib/format/money";
import { KIND_LABEL, loansPost } from "@/lib/loans";

const inr = (amount: number) => formatMoney({ amount: amount.toFixed(2), currency: "INR" }).text;

interface PartPayment {
  label: string;
  assumptions: string[];
  options?: { kind: string; months_saved: number; new_emi: { amount: string; currency?: string } }[];
}

/** One prepayment, worked out by the loans service: fewer months, or a lower EMI. Nothing is saved. */
export function PrepayForm({ loanId }: { loanId: string }) {
  const [amount, setAmount] = useState("1,00,000");
  const [result, setResult] = useState<PartPayment | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setResult(null);
    const value = parseAmountInput(amount);
    if (!value || Number(value) <= 0) {
      setProblem("Enter the amount to prepay, like 1,00,000.");
      return;
    }
    const out = await loansPost<PartPayment>("/calculators/part-payment", { loan_id: loanId, amount: value }, fetch, csrfToken());
    setProblem(out.problem);
    setResult(out.data);
  }

  return (
    <div className="space-y-2">
      <form onSubmit={submit} noValidate className="flex flex-wrap items-end gap-3">
        <Input label="One-time prepayment (₹)" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
        <Button type="submit" variant="secondary">
          Work it out
        </Button>
      </form>
      <div role="status" className="space-y-1">
        {result ? (
          <>
            {result.options?.map((o) => (
              <p key={o.kind}>
                {o.kind === "tenure" ? "Keep the EMI" : "Lower the EMI"}: EMI{" "}
                {formatMoney({ amount: o.new_emi.amount, currency: o.new_emi.currency ?? "INR" }).text}, {o.months_saved} months saved.
              </p>
            ))}
            <p className="text-sm text-fg-secondary">{[result.label, ...result.assumptions].join(". ")}</p>
          </>
        ) : null}
      </div>
      {problem ? (
        <Alert tone="danger" title="Couldn't work that out" live>
          {problem}
        </Alert>
      ) : null}
    </div>
  );
}

/** The EMI calculator: plain arithmetic in the browser, a projection that saves nothing. */
export function EmiCalculator() {
  const [loan, setLoan] = useState("10,00,000");
  const [rate, setRate] = useState("8.5");
  const [months, setMonths] = useState("120");
  const [result, setResult] = useState<{ emi: number; interest: number } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  function submit(event: FormEvent) {
    event.preventDefault();
    const principal = Number(parseAmountInput(loan) ?? 0);
    const monthly = Number(rate) / 1200;
    const n = Number(months);
    if (!(principal > 0 && n > 0 && monthly >= 0)) {
      setResult(null);
      setProblem("Enter the loan amount, the rate and the months.");
      return;
    }
    const emi = monthly ? (principal * monthly * Math.pow(1 + monthly, n)) / (Math.pow(1 + monthly, n) - 1) : principal / n;
    setProblem(null);
    setResult({ emi, interest: emi * n - principal });
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Work out EMI" className="max-w-reading space-y-3 rounded-card border border-line-subtle bg-surface p-4">
      <Input label="Loan amount (₹)" inputMode="decimal" value={loan} onChange={(e) => setLoan(e.target.value)} />
      <Input label="Rate a year (%)" inputMode="decimal" value={rate} onChange={(e) => setRate(e.target.value)} />
      <Input label="Months" type="number" value={months} onChange={(e) => setMonths(e.target.value)} />
      <Button type="submit">Work out EMI</Button>
      <div role="status">
        {result ? (
          <p>
            EMI about <strong>{inr(result.emi)}</strong>; total interest about {inr(result.interest)}. Projection.
          </p>
        ) : null}
      </div>
      {problem ? (
        <Alert tone="danger" title="Couldn't work that out" live>
          {problem}
        </Alert>
      ) : null}
    </form>
  );
}

/** Add a loan: the lender and terms. An amount left blank stays Unknown, never zero. */
export function NewLoanForm({ ownerPersonId, today }: { ownerPersonId: string; today: string }) {
  const router = useRouter();
  const [values, setValues] = useState({ kind: "personal", nickname: "", lender: "", outstanding: "", rate: "", emi: "", day: "5", asOf: today });
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const set = (field: keyof typeof values) => (e: { target: { value: string } }) => setValues({ ...values, [field]: e.target.value });

  async function submit(event: FormEvent) {
    event.preventDefault();
    const outstanding = values.outstanding.trim() ? parseAmountInput(values.outstanding) : null;
    const emi = values.emi.trim() ? parseAmountInput(values.emi) : null;
    const day = values.day.trim() ? Number(values.day) : null;
    let wrong: string | null = null;
    if (!values.nickname.trim()) wrong = "Give the loan a name, like “Home loan”.";
    else if (values.outstanding.trim() && !outstanding) wrong = "Enter the amount outstanding like 3,50,000, or leave it blank.";
    else if (values.emi.trim() && !emi) wrong = "Enter the EMI like 12,800.";
    else if (emi && !values.rate.trim()) wrong = "Add the rate a year to record the EMI.";
    else if (day !== null && !(Number.isInteger(day) && day >= 1 && day <= 31)) wrong = "Enter an EMI day from 1 to 31.";
    else if (!values.asOf) wrong = "Choose the date these figures are from.";
    setProblem(wrong);
    if (wrong) return;
    setBusy(true);
    const out = await loansPost<{ id: string }>(
      "/loans",
      {
        kind: values.kind,
        nickname: values.nickname.trim(),
        open_date: values.asOf,
        holders: [{ person_id: ownerPersonId, legal_pct: "100" }],
        lender_name: values.lender.trim(),
        emi_day: day,
        terms: values.rate.trim() ? { fixed_rate: values.rate.trim(), emi_amount: emi } : undefined,
        opening_outstanding: outstanding,
        opening_date: values.asOf,
      },
      fetch,
      csrfToken(),
    );
    setBusy(false);
    setProblem(out.problem);
    if (out.data) router.push(`/loans/${out.data.id}`);
  }

  return (
    <form onSubmit={submit} noValidate aria-label="Add the loan" className="max-w-reading space-y-3 rounded-card border border-line-subtle bg-surface p-4">
      <label className="grid gap-1 text-sm font-medium">
        What kind of loan
        <select className={FIELD} value={values.kind} onChange={set("kind")}>
          {Object.entries(KIND_LABEL).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <Input label="Name" value={values.nickname} onChange={set("nickname")} />
      <Input label="Lender" value={values.lender} onChange={set("lender")} />
      <Input label="Amount outstanding (₹)" hint="Leave blank if you don't know." inputMode="decimal" value={values.outstanding} onChange={set("outstanding")} />
      <Input label="Rate a year (%)" inputMode="decimal" value={values.rate} onChange={set("rate")} />
      <Input label="EMI (₹)" inputMode="decimal" value={values.emi} onChange={set("emi")} />
      <Input label="EMI day" type="number" value={values.day} onChange={set("day")} />
      <Input label="As of date" type="date" value={values.asOf} onChange={set("asOf")} />
      {problem ? (
        <Alert tone="danger" title="Check this" live>
          {problem}
        </Alert>
      ) : null}
      <Button type="submit" loading={busy}>
        Add the loan
      </Button>
    </form>
  );
}
