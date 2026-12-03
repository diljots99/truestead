"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { call, type ImportDetail, REASON_WORDS, type ReviewItem } from "@/lib/imports";

const CONFIRMABLE = new Set(["opening_gap", "lines_outside_period", "scanned_uncertain", "ai_read_review"]);

interface Props {
  item: ReviewItem;
  importId: string;
  candidates?: ImportDetail["candidate_accounts"];
  isSheet: boolean;
}

/** One review reason, what it means, and the one thing to do about it (FR-031). */
export function ReviewReasonCard({ item, importId, candidates = [], isSheet }: Props) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [account, setAccount] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");

  async function run(path: string, body?: unknown) {
    setBusy(true);
    setError(null);
    const result = await call(path, "POST", body ?? {});
    setBusy(false);
    if (!result.ok) setError(result.data.detail ?? "That did not work. Nothing was changed.");
    else router.refresh();
  }

  const detail = item.detail as Record<string, unknown>;
  const prefill = (detail.prefill ?? {}) as { institution_code?: string; last4?: string };

  return (
    <article className="space-y-2 rounded-card border border-line-subtle bg-surface p-4" aria-label={REASON_WORDS[item.reason]}>
      <h3 className="font-semibold">{REASON_WORDS[item.reason] ?? item.reason}</h3>
      <p className="text-sm text-fg-secondary">{item.action}.</p>

      {(item.reason === "account_needed" || item.reason === "account_ambiguous") && (
        <div className="space-y-2">
          {candidates.length > 0 && (
            <div className="flex flex-wrap items-end gap-2">
              <label className="text-sm">
                Account
                <select className={FIELD} value={account} onChange={(e) => setAccount(e.target.value)}>
                  <option value="">Choose an account</option>
                  {candidates.map((c) => (
                    <option key={c.account_id} value={c.account_id}>
                      {c.name} {c.last4 ? `••${c.last4}` : ""}
                    </option>
                  ))}
                </select>
              </label>
              <button type="button" className={BUTTON_PRIMARY} disabled={!account || busy} onClick={() => void run(`/imports/${importId}/account`, { account_id: account })}>
                Use this account
              </button>
            </div>
          )}
          {item.reason === "account_needed" && (
            <div className="flex flex-wrap items-end gap-2">
              <label className="text-sm">
                Name for the new account
                <input className={FIELD} value={name} onChange={(e) => setName(e.target.value)} />
              </label>
              <button type="button" className={BUTTON_SECONDARY} disabled={!name.trim() || busy} onClick={() => void run(`/imports/${importId}/account`, { create: { name, type: "savings" } })}>
                Create the account from this statement
              </button>
              {prefill.last4 ? <span className="text-sm text-fg-secondary">Ends in {prefill.last4}</span> : null}
            </div>
          )}
        </div>
      )}

      {item.reason === "password_needed" && (
        <form
          className="flex flex-wrap items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            void run(`/imports/${importId}/unlock`, { password });
          }}
        >
          <label className="text-sm">
            Password for this file
            <input className={FIELD} type="password" autoComplete="off" value={password} onChange={(e) => setPassword(e.target.value)} />
          </label>
          <button type="submit" className={BUTTON_PRIMARY} disabled={!password || busy}>
            Open this file
          </button>
        </form>
      )}

      {CONFIRMABLE.has(item.reason) && (
        <button type="button" className={BUTTON_SECONDARY} disabled={busy} onClick={() => void run(`/imports/${importId}/confirm/${item.reason}`)}>
          {item.reason === "opening_gap" ? "Accept this opening balance" : "I have checked this"}
        </button>
      )}

      {item.reason === "format_unrecognised" && isSheet && (
        <p className="text-sm">Map the columns below, once. The next file with the same columns needs no questions.</p>
      )}
      {item.reason === "format_unrecognised" && !isSheet && (
        <p className="text-sm">
          Ask your assistant to add a reader in <a className="underline" href="/settings/assistant">Settings, Assistant</a>, or add a complete copy of the file.
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      )}
    </article>
  );
}
