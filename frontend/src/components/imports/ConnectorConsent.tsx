"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import { call, shortDate } from "@/lib/imports";

const SCOPES: [string, string][] = [
  ["readers:read", "See the readers you have, and how a statement format is described"],
  ["statements:read_for_review", "Read statements that are waiting for a reader, with account numbers hidden"],
  ["readers:validate", "Test a reader against those statements without saving it"],
  ["readers:submit", "Save a reader, only if every sample statement balances exactly"],
  ["imports:rerun", "Ask for a waiting statement to be read again"],
];

interface Grant {
  id: string;
  client_name: string;
  scopes: string[];
  redaction: string;
  expires_at: string;
  revoked_at?: string | null;
  last_used_at?: string | null;
}

/**
 * The consent page for the assistant connector (FR-009c): says plainly what the assistant can and
 * cannot do, issues a token that is shown once, and lets the owner revoke it at once.
 */
export function ConnectorConsent({ grants, proto = false }: { grants: Grant[]; proto?: boolean }) {
  const router = useRouter();
  const [name, setName] = useState("My assistant");
  const [picked, setPicked] = useState<string[]>(SCOPES.map(([s]) => s));
  const [redaction, setRedaction] = useState("standard");
  const [token, setToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function grant() {
    setError(null);
    const result = await call<{ token?: string }>("/assistant/grants", "POST", { client_name: name, scopes: picked, redaction });
    if (!result.ok) setError(result.data.detail ?? "Access could not be given.");
    else {
      setToken(result.data.token ?? null);
      router.refresh();
    }
  }

  async function revoke(id: string) {
    const result = await call(`/assistant/grants/${id}`, "DELETE");
    if (!result.ok) setError(result.data.detail ?? "Access could not be removed.");
    else router.refresh();
  }

  return (
    <div className="space-y-6">
      <Alert tone="info" title="What an assistant can and cannot do">
        It can study statements Truestead could not read and help write a reader for that bank. It cannot see your accounts,
        balances or transactions, post or delete anything, or read your mail. You can remove its access at any moment.
      </Alert>
      <form
        className="space-y-3 rounded-card border border-line-subtle bg-surface p-4"
        onSubmit={(e) => {
          e.preventDefault();
          void grant();
        }}
      >
        <h2 className="text-lg font-semibold">Connect an assistant</h2>
        <label className="block text-sm">Name<input className={FIELD} value={name} onChange={(e) => setName(e.target.value)} /></label>
        <fieldset className="space-y-1">
          <legend className="text-sm font-medium">It may</legend>
          {SCOPES.map(([scope, words]) => (
            <label key={scope} className="flex items-start gap-2 text-sm">
              <input type="checkbox" checked={picked.includes(scope)} onChange={(e) => setPicked(e.target.checked ? [...picked, scope] : picked.filter((s) => s !== scope))} />
              {words}
            </label>
          ))}
        </fieldset>
        <label className="block text-sm">
          What is hidden from it
          <select className={FIELD} value={redaction} onChange={(e) => setRedaction(e.target.value)}>
            <option value="standard">Account, card, PAN and phone numbers</option>
            <option value="strict">Also names</option>
          </select>
        </label>
        <button type="submit" className={BUTTON_PRIMARY} disabled={picked.length === 0}>Give this access for 30 days</button>
        {error && <p role="alert" className="text-sm text-danger-fg">{error}</p>}
      </form>
      {token && (
        <Alert tone="warning" title="Copy this token now: it is shown only once" live>
          <code className="break-all">{token}</code>
        </Alert>
      )}
      {proto ? (
        <ProtoTable
          caption="Assistants with access"
          columns={[{ h: "Name" }, { h: "May" }, { h: "Access until" }, { h: "Action" }]}
          empty="No assistant is connected."
          rows={grants.map((g) => [
            g.client_name,
            g.scopes.length === 0 ? "Nothing" : g.scopes.every((x) => x.endsWith(":read") || x.endsWith("read_for_review")) ? "Read only" : "Read and propose changes",
            g.revoked_at ? "Removed" : shortDate(g.expires_at),
            g.revoked_at ? (
              "–"
            ) : (
              <button key="a" type="button" className={BUTTON_SECONDARY} onClick={() => void revoke(g.id)}>
                Revoke<span className="sr-only"> {g.client_name}</span>
              </button>
            ),
          ])}
        />
      ) : null}
      <ul className={proto ? "hidden" : "space-y-2"}>
        {grants.map((g) => (
          <li key={g.id} className="flex flex-wrap items-center gap-3 rounded-card border border-line-subtle bg-surface p-3 text-sm">
            <span className="flex-1">
              <strong>{g.client_name}</strong> · {g.revoked_at ? "removed" : `until ${shortDate(g.expires_at)}`}
              {g.last_used_at ? ` · last used ${shortDate(g.last_used_at)}` : " · never used"}
            </span>
            {!g.revoked_at && (
              <button type="button" className={BUTTON_SECONDARY} onClick={() => void revoke(g.id)}>Remove access now</button>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
