"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { ProtoCard } from "@/components/ui/Page";
import { Select } from "@/components/ui/Select";
import { f05 } from "@/lib/f05";

/** "Match a bank credit to rent": pick a recent credit and the tenant it was for. It can be reversed from the ledger. */
export function MatchCredit({
  credits,
  tenancies,
}: {
  credits: { value: string; label: string }[];
  tenancies: { value: string; label: string }[];
}) {
  const router = useRouter();
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    const result = await f05("POST", `/tenancies/${String(form.get("tenancy"))}/rent-matches`, { entry_id: String(form.get("credit")) }, "Couldn't match that. Nothing was changed.");
    setBusy(false);
    setMessage(result.ok ? { ok: true, text: "Matched to rent." } : { ok: false, text: result.message });
    if (result.ok) router.refresh();
  }

  return (
    <ProtoCard title="Match a bank credit to rent">
      {credits.length === 0 || tenancies.length === 0 ? (
        <p>{tenancies.length === 0 ? "No tenants to match to." : "No recent bank credits to match."}</p>
      ) : (
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => void submit(e)} aria-label="Match a bank credit to a tenant">
          <Select label="Bank credit" name="credit" options={credits} />
          <Select label="Tenant" name="tenancy" options={tenancies} />
          <Button type="submit" disabled={busy}>Match</Button>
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
