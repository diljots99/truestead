"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { f05 } from "@/lib/f05";
import { formatMoney } from "@/lib/format/money";
import { inr } from "@/lib/properties";

interface Deduction {
  kind: string;
  amount: string;
}

/** The security deposit and moving out, on the rules the backend already has (specs/026 US6). */
export function DepositPanel({ tenancyId, held }: { tenancyId: string; held: string }) {
  const router = useRouter();
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [deductions, setDeductions] = useState<Deduction[]>([]);
  const [moveOutStarted, setMoveOutStarted] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);

  async function send<T>(path: string, body: Record<string, unknown>, done: string): Promise<T | null> {
    setBusy(true);
    setMessage(null);
    const result = await f05<T>("POST", path, body, "Couldn't save that. Nothing was changed.");
    setBusy(false);
    if (!result.ok) {
      setMessage({ ok: false, text: result.message });
      return null;
    }
    setMessage({ ok: true, text: done });
    router.refresh();
    return result.data;
  }

  const value = (form: FormData, name: string) => String(form.get(name) ?? "").trim();

  async function receive(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await send(`/tenancies/${tenancyId}/deposit`, { amount: value(form, "amount"), on: value(form, "on") }, "Deposit recorded.");
  }

  async function moveOut(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const made = await send<unknown>(
      `/tenancies/${tenancyId}/move-out`,
      { moved_out_on: value(form, "moved_out_on"), inspection_notes: value(form, "inspection_notes"), deductions },
      "Move-out started. Nothing is paid back until you settle.",
    );
    if (made !== null) setMoveOutStarted(true);
  }

  async function settle() {
    const result = await send<{ refund: string; shortfall: string }>(`/tenancies/${tenancyId}/move-out/settle`, {}, "Deposit settled.");
    setConfirming(false);
    if (result) {
      setMessage({
        ok: true,
        text: `Settled. Refund ${formatMoney(inr(result.refund)).text}, shortfall ${formatMoney(inr(result.shortfall)).text}.`,
      });
    }
  }

  return (
    <div className="space-y-6">
      <p className="text-sm">
        Deposit held: <strong>{formatMoney(inr(held)).text}</strong>
      </p>
      {message ? (
        <Alert tone={message.ok ? "success" : "danger"} title={message.ok ? "Done" : "Not saved"} live>
          {message.text}
        </Alert>
      ) : null}

      <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => void receive(e)} aria-label="Record a deposit">
        <Input label="Deposit amount" name="amount" inputMode="decimal" required />
        <Input label="Received on" name="on" type="date" required />
        <Button type="submit" variant="secondary" disabled={busy}>Record deposit</Button>
      </form>

      <form className="space-y-3" onSubmit={(e) => void moveOut(e)} aria-label="Start move-out">
        <h3 className="font-semibold">Moving out</h3>
        <div className="flex flex-wrap items-end gap-3">
          <Input label="Moved out on" name="moved_out_on" type="date" required />
          <Input label="Inspection notes" name="inspection_notes" />
        </div>
        <ul className="space-y-1 text-sm">
          {deductions.map((d, i) => (
            <li key={i} className="flex items-center gap-3">
              {d.kind}: {formatMoney(inr(d.amount)).text}
              <Button variant="ghost" onClick={() => setDeductions(deductions.filter((_, j) => j !== i))}>Remove</Button>
            </li>
          ))}
        </ul>
        <DeductionAdder onAdd={(d) => setDeductions([...deductions, d])} />
        <Button type="submit" variant="secondary" disabled={busy}>Start move-out</Button>
      </form>

      <div className="space-y-2">
        <h3 className="font-semibold">Settle the deposit</h3>
        <p className="max-w-reading text-sm text-fg-secondary">
          Settling works out the refund after the deductions and records it. It cannot be undone here.
          {moveOutStarted ? "" : " Start the move-out first."}
        </p>
        {confirming ? (
          <div className="flex flex-wrap items-center gap-3">
            <span className="text-sm">Settle now?</span>
            <Button variant="danger" onClick={() => void settle()} disabled={busy}>Yes, settle</Button>
            <Button variant="secondary" onClick={() => setConfirming(false)}>No, go back</Button>
          </div>
        ) : (
          <Button variant="secondary" onClick={() => setConfirming(true)} disabled={busy}>Settle the deposit</Button>
        )}
      </div>
    </div>
  );
}

function DeductionAdder({ onAdd }: { onAdd: (d: Deduction) => void }) {
  const [kind, setKind] = useState("");
  const [amount, setAmount] = useState("");
  return (
    <div className="flex flex-wrap items-end gap-3">
      <Input label="Deduction for" value={kind} onChange={(e) => setKind(e.target.value)} />
      <Input label="Deduction amount" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
      <Button
        variant="secondary"
        disabled={!kind.trim() || !amount.trim()}
        onClick={() => {
          onAdd({ kind: kind.trim(), amount: amount.trim() });
          setKind("");
          setAmount("");
        }}
      >
        Add deduction
      </Button>
    </div>
  );
}
