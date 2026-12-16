"use client";

import Decimal from "decimal.js";
import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { KeyValue, ProtoCard } from "@/components/ui/Page";
import { f05 } from "@/lib/f05";
import { inr } from "@/lib/properties";

const money = (a: Decimal.Value) => <Money value={inr(new Decimal(a).toFixed(2))} />;
const today = () => new Date().toISOString().slice(0, 10);
const AMOUNT = /^\d+(\.\d{1,2})?$/;

/** Record more deposit received (the deposit card of the prototype's deposit tab). */
export function RecordDeposit({ tenancyId }: { tenancyId: string }) {
  const router = useRouter();
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    const result = await f05("POST", `/tenancies/${tenancyId}/deposit`, { amount: String(form.get("amount") ?? "").trim(), on: String(form.get("on") ?? "") }, "Couldn't save that. Nothing was changed.");
    setBusy(false);
    setMessage(result.ok ? { ok: true, text: "Deposit recorded." } : { ok: false, text: result.message });
    if (result.ok) router.refresh();
  }

  return (
    <form className="space-y-3" onSubmit={(e) => void submit(e)} aria-label="Record more deposit">
      <div className="flex flex-wrap items-end gap-3">
        <Input label="Deposit amount (₹)" name="amount" inputMode="decimal" required />
        <Input label="Received on" name="on" type="date" defaultValue={today()} required />
        <Button type="submit" variant="secondary" disabled={busy}>Record more deposit</Button>
      </div>
      {message ? (
        <Alert tone={message.ok ? "success" : "danger"} title={message.ok ? "Done" : "Not saved"} live>
          {message.text}
        </Alert>
      ) : null}
    </form>
  );
}

interface Deduction {
  kind: string;
  amount: string;
}

/**
 * The prototype's move-out card: add each deduction, check the refund, then confirm. Deductions and
 * refund always add up to the deposit; anything above it stays owed by the tenant.
 */
export function MoveOutSettlement({ tenancyId, held, owed }: { tenancyId: string; held: string; owed: string }) {
  const router = useRouter();
  const [deductions, setDeductions] = useState<Deduction[]>([]);
  const [adding, setAdding] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [movedOut, setMovedOut] = useState(today());
  const [notes, setNotes] = useState("");
  const [kind, setKind] = useState("");
  const [amount, setAmount] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const total = deductions.reduce((s, d) => s.plus(d.amount), new Decimal(0));
  const heldD = new Decimal(held);
  const applied = Decimal.min(heldD, total);
  const refund = heldD.minus(applied);
  const short = total.minus(applied);
  const canAdd = kind.trim() !== "" && AMOUNT.test(amount.trim()) && new Decimal(amount.trim()).gt(0);

  async function confirm() {
    setBusy(true);
    setMessage(null);
    const made = await f05("POST", `/tenancies/${tenancyId}/move-out`, { moved_out_on: movedOut, inspection_notes: notes, deductions }, "Couldn't start the move-out. Nothing was changed.");
    if (!made.ok) {
      setBusy(false);
      setMessage({ ok: false, text: made.message });
      return;
    }
    const settled = await f05<{ refund: string; shortfall: string }>("POST", `/tenancies/${tenancyId}/move-out/settle`, {}, "The move-out was saved but settling failed. Nothing is paid back yet.");
    setBusy(false);
    setConfirming(false);
    if (!settled.ok) {
      setMessage({ ok: false, text: settled.message });
      return;
    }
    setMessage({ ok: true, text: `Settled. Refund ${new Decimal(settled.data.refund).toFixed(2)}, shortfall ${new Decimal(settled.data.shortfall).toFixed(2)}.` });
    router.refresh();
  }

  function add(event?: FormEvent) {
    event?.preventDefault();
    if (!canAdd) return;
    setDeductions([...deductions, { kind: kind.trim(), amount: new Decimal(amount.trim()).toFixed(2) }]);
    setKind("");
    setAmount("");
    setAdding(false);
  }

  return (
    <ProtoCard
      title="Move-out and settlement"
      actions={
        <>
          <Button variant="secondary" onClick={() => setAdding(true)}>Add a deduction</Button>
          {new Decimal(owed).gt(0) ? (
            <Button variant="secondary" onClick={() => setDeductions([...deductions, { kind: "Rent and charges owed", amount: new Decimal(owed).toFixed(2) }])}>
              Deduct what is owed
            </Button>
          ) : null}
          <Button onClick={() => setConfirming(true)} disabled={busy}>Confirm move-out</Button>
        </>
      }
    >
      <p className="text-sm text-fg-secondary">
        Add each deduction, check the refund, then confirm. Deductions and refund always add up to the deposit; anything above it stays owed by the tenant.
      </p>
      {deductions.length === 0 ? (
        <p>No deductions yet.</p>
      ) : (
        <ul className="divide-y divide-line-subtle">
          {deductions.map((d, i) => (
            <li key={i} className="flex items-center justify-between gap-3 py-2">
              <span>{d.kind}</span>
              <span className="flex items-center gap-2">
                {money(d.amount)}
                <Button variant="ghost" size="compact" onClick={() => setDeductions(deductions.filter((_, j) => j !== i))}>
                  Remove<span className="sr-only"> {d.kind}</span>
                </Button>
              </span>
            </li>
          ))}
        </ul>
      )}
      {adding ? (
        <form className="flex flex-wrap items-end gap-3" onSubmit={add} aria-label="Add a deduction">
          <Input label="Deduction for" value={kind} onChange={(e) => setKind(e.target.value)} />
          <Input label="Deduction amount (₹)" inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
          <Button type="submit" variant="secondary" disabled={!canAdd}>Add</Button>
          <Button variant="ghost" onClick={() => setAdding(false)}>Cancel</Button>
        </form>
      ) : null}
      <KeyValue
        rows={[
          ["Deposit held", money(heldD)],
          ["Deductions taken from it", money(applied)],
          ["To refund", <b key="r">{money(refund)}</b>],
          ["Still owed by tenant", money(short)],
        ]}
      />
      <div className="flex flex-wrap items-end gap-3">
        <Input label="Moved out on" type="date" value={movedOut} onChange={(e) => setMovedOut(e.target.value)} />
        <Input label="Inspection notes" value={notes} onChange={(e) => setNotes(e.target.value)} />
      </div>
      {confirming ? (
        <div className="flex flex-wrap items-center gap-3">
          <span className="text-sm">Move out and settle the deposit now? It cannot be undone here.</span>
          <Button variant="danger" onClick={() => void confirm()} loading={busy}>Yes, settle</Button>
          <Button variant="secondary" onClick={() => setConfirming(false)}>No, go back</Button>
        </div>
      ) : null}
      {message ? (
        <Alert tone={message.ok ? "success" : "danger"} title={message.ok ? "Done" : "Not saved"} live>
          {message.text}
        </Alert>
      ) : null}
    </ProtoCard>
  );
}
