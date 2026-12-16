"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { ProtoCard } from "@/components/ui/Page";
import { Select } from "@/components/ui/Select";
import { f05 } from "@/lib/f05";

const NEXT: Record<string, { to: string; label: string } | undefined> = {
  open: { to: "approved", label: "Approve" },
  approved: { to: "in_progress", label: "Start" },
  in_progress: { to: "done", label: "Mark done" },
};

/** The one next step for a repair (the prototype's Start and Mark done), or nothing when it is finished. */
export function TicketButton({ ticketId, status, issue }: { ticketId: string; status: string; issue: string }) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<string | null>(null);
  const step = NEXT[status];
  if (!step) return null;

  async function go() {
    setBusy(true);
    setProblem(null);
    const result = await f05("POST", `/tickets/${ticketId}/transition`, { to: step!.to }, "Couldn't change that. Nothing was changed.");
    setBusy(false);
    if (!result.ok) return setProblem(result.message);
    router.refresh();
  }

  return (
    <span>
      <Button variant="secondary" size="compact" onClick={() => void go()} loading={busy}>
        {step.label}<span className="sr-only"> {issue}</span>
      </Button>
      {problem ? <span role="alert" className="block text-sm text-danger-fg">{problem}</span> : null}
    </span>
  );
}

/** Record a repair against a property. */
export function RecordRepair({ properties }: { properties: { value: string; label: string }[] }) {
  const router = useRouter();
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    const result = await f05(
      "POST",
      `/properties/${String(form.get("property"))}/tickets`,
      { issue: String(form.get("issue") ?? "").trim(), priority: String(form.get("priority")), cost_bearer: String(form.get("cost_bearer")) },
      "Couldn't save that. Nothing was changed.",
    );
    setBusy(false);
    setMessage(result.ok ? { ok: true, text: "Repair recorded." } : { ok: false, text: result.message });
    if (result.ok) {
      (event.target as HTMLFormElement).reset();
      router.refresh();
    }
  }

  return (
    <ProtoCard title="Record a repair">
      {properties.length === 0 ? (
        <p>Add a property first.</p>
      ) : (
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => void submit(e)} aria-label="Record a repair">
          {properties.length > 1 ? <Select label="Property" name="property" options={properties} /> : <input type="hidden" name="property" value={properties[0].value} />}
          <Input label="What is wrong" name="issue" required />
          <Select label="Priority" name="priority" defaultValue="normal" options={["low", "normal", "high", "urgent"].map((v) => ({ value: v, label: v[0].toUpperCase() + v.slice(1) }))} />
          <Select label="Who pays" name="cost_bearer" defaultValue="owner" options={[{ value: "owner", label: "You" }, { value: "tenant", label: "Tenant" }]} />
          <Button type="submit" disabled={busy}>Record a repair</Button>
        </form>
      )}
      {message ? (
        <Alert tone={message.ok ? "success" : "danger"} title={message.ok ? "Done" : "Not saved"} live>
          {message.text}
        </Alert>
      ) : null}
    </ProtoCard>
  );
}
