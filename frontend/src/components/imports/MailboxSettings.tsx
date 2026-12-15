"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import { call, shortDate } from "@/lib/imports";

interface Mailbox {
  id: string;
  provider: string;
  address: string;
  status: string;
  start_date: string;
  last_collected_at?: string | null;
  last_error?: string | null;
  senders?: { sender_address: string; accepts: string }[];
}

const STATUS_WORDS: Record<string, string> = {
  active: "Collecting",
  needs_reconnect: "Needs you to connect it again",
  error: "Trouble reaching it",
  disconnected: "Disconnected",
};

/** Mailboxes the household lets Truestead read, only from the senders listed (FR-027, SC-007). */
export function MailboxSettings({ mailboxes, proto = false }: { mailboxes: Mailbox[]; proto?: boolean }) {
  const router = useRouter();
  const [error, setError] = useState<string | null>(null);
  const [form, setForm] = useState({ address: "", host: "imap.gmail.com", password: "", start: "", sender: "", accepts: "statements" });

  async function connect() {
    setError(null);
    const result = await call("/mailboxes", "POST", {
      provider: "imap",
      address: form.address,
      credential_kind: "app_password",
      credential: form.password,
      imap_host: form.host,
      start_date: form.start,
      senders: [{ sender_address: form.sender, accepts: form.accepts }],
    });
    if (!result.ok) setError(result.data.detail ?? "That mailbox could not be connected.");
    else {
      setForm({ ...form, password: "" });
      router.refresh();
    }
  }

  async function disconnect(id: string) {
    const result = await call(`/mailboxes/${id}`, "DELETE");
    if (!result.ok) setError(result.data.detail ?? "That mailbox could not be disconnected.");
    else router.refresh();
  }

  return (
    <div className="space-y-6">
      <Alert tone="info" title="Only the senders you list are ever read">
        Truestead asks your mail provider only for messages from those addresses, since the date you choose. Nothing else is
        listed or downloaded, and it can never send, move or delete mail.
      </Alert>
      {proto ? (
        <ProtoTable
          caption="Connected mailboxes"
          columns={[{ h: "Mailbox" }, { h: "Reads from" }, { h: "Since" }, { h: "Action" }]}
          empty="No mailbox is connected."
          rows={mailboxes.map((m) => [
            <span key="m">
              {m.address}
              <span className="block text-sm text-fg-secondary">{STATUS_WORDS[m.status] ?? m.status}</span>
              {m.last_error ? <span className="block text-sm text-danger-fg">{m.last_error}</span> : null}
            </span>,
            (m.senders ?? []).map((s) => s.sender_address).join(", "),
            shortDate(m.start_date),
            <button key="a" type="button" className={BUTTON_SECONDARY} onClick={() => void disconnect(m.id)}>
              Disconnect<span className="sr-only"> {m.address} and forget the password</span>
            </button>,
          ])}
        />
      ) : null}
      <ul className={proto ? "hidden" : "space-y-3"}>
        {mailboxes.map((m) => (
          <li key={m.id} className="space-y-1 rounded-card border border-line-subtle bg-surface p-4">
            <p className="font-medium">{m.address}</p>
            <p className="text-sm text-fg-secondary">
              {STATUS_WORDS[m.status] ?? m.status} · reading mail since {shortDate(m.start_date)} · from{" "}
              {(m.senders ?? []).map((s) => s.sender_address).join(", ")}
            </p>
            {m.last_error && <p className="text-sm text-danger-fg">{m.last_error}</p>}
            <button type="button" className={BUTTON_SECONDARY} onClick={() => void disconnect(m.id)}>
              Disconnect and forget the password
            </button>
          </li>
        ))}
        {!proto && mailboxes.length === 0 && <li className="text-sm text-fg-secondary">No mailbox is connected.</li>}
      </ul>
      <form
        className="grid max-w-xl gap-3 rounded-card border border-line-subtle bg-surface p-4"
        onSubmit={(e) => {
          e.preventDefault();
          void connect();
        }}
      >
        <h2 className="text-lg font-semibold">Connect a mailbox</h2>
        <label className="text-sm">Email address<input className={FIELD} type="email" value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} /></label>
        <label className="text-sm">Mail server (IMAP)<input className={FIELD} value={form.host} onChange={(e) => setForm({ ...form, host: e.target.value })} /></label>
        <label className="text-sm">App password (never your main password)<input className={FIELD} type="password" autoComplete="off" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></label>
        <label className="text-sm">Read mail since<input className={FIELD} type="date" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} /></label>
        <label className="text-sm">Sender to collect from<input className={FIELD} type="email" value={form.sender} onChange={(e) => setForm({ ...form, sender: e.target.value })} /></label>
        <label className="text-sm">
          They send
          <select className={FIELD} value={form.accepts} onChange={(e) => setForm({ ...form, accepts: e.target.value })}>
            <option value="statements">Statements</option>
            <option value="alerts">Transaction alerts</option>
            <option value="both">Both</option>
          </select>
        </label>
        <button type="submit" className={BUTTON_PRIMARY} disabled={!form.address || !form.password || !form.start || !form.sender}>
          Connect this mailbox
        </button>
        {error && <p role="alert" className="text-sm text-danger-fg">{error}</p>}
      </form>
    </div>
  );
}
