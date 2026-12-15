"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { f05 } from "@/lib/f05";

/** Make a draft bill for a month. The backend works the lines out from rent, meter charges and repairs billed to the tenant. */
export function NewTenantBill({
  tenancyId,
  tenancies,
}: {
  tenancyId?: string;
  tenancies?: { value: string; label: string }[];
}) {
  const router = useRouter();
  const [message, setMessage] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const first = `${new Date().toISOString().slice(0, 7)}-01`;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const period = String(form.get("period") ?? "");
    const id = tenancyId ?? String(form.get("tenancy") ?? "");
    setBusy(true);
    setMessage(null);
    const result = await f05("POST", `/tenancies/${id}/bills`, { period }, "Couldn't make the draft. Nothing was changed.");
    setBusy(false);
    if (!result.ok) return setMessage(result.message);
    router.refresh();
  }

  return (
    <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => void submit(e)} aria-label="New bill for this tenant">
      {tenancies ? <Select label="Tenant" name="tenancy" options={tenancies} /> : null}
      <Input label="Bill for the month starting" name="period" type="date" defaultValue={first} required />
      <Button type="submit" disabled={busy || (tenancies !== undefined && tenancies.length === 0)}>New bill for this tenant</Button>
      {message ? (
        <div className="basis-full">
          <Alert tone="danger" title="Not saved" live>{message}</Alert>
        </div>
      ) : null}
    </form>
  );
}

/** Issue a draft to the tenant or void a bill. Issued lines cannot be changed. */
export function BillButtons({ billId, status }: { billId: string; status: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [asking, setAsking] = useState(false);
  const [reason, setReason] = useState("");
  const [message, setMessage] = useState<string | null>(null);

  async function run(path: string, body: Record<string, unknown>) {
    setBusy(true);
    setMessage(null);
    const result = await f05("POST", path, body, "Couldn't save that. Nothing was changed.");
    setBusy(false);
    if (!result.ok) return setMessage(result.message);
    setAsking(false);
    router.refresh();
  }

  if (status === "void") return <p className="text-sm text-fg-secondary">This bill is voided. Make a new one if it needs changing.</p>;
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-2">
        {status === "draft" ? <Button onClick={() => void run(`/bills/${billId}/issue`, {})} disabled={busy}>Issue to tenant</Button> : null}
        <Button variant="secondary" onClick={() => setAsking(true)} disabled={busy}>{status === "draft" ? "Delete draft" : "Void this bill"}</Button>
      </div>
      {asking ? (
        <form
          className="flex flex-wrap items-end gap-3"
          aria-label="Void this bill"
          onSubmit={(e) => {
            e.preventDefault();
            void run(`/bills/${billId}/void`, { reason });
          }}
        >
          <Input label="Reason" value={reason} onChange={(e) => setReason(e.target.value)} required />
          <Button type="submit" variant="danger" disabled={busy || !reason.trim()}>Yes, void it</Button>
          <Button variant="ghost" onClick={() => setAsking(false)}>No, go back</Button>
        </form>
      ) : null}
      {message ? <Alert tone="danger" title="Not saved" live>{message}</Alert> : null}
      <p className="text-sm text-fg-secondary">Issued lines cannot be changed; void the bill and make a new one.</p>
    </div>
  );
}
