"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import { csrfToken, newIdempotencyKey } from "@/lib/api/client";
import { dateWords, type ShareGrant } from "@/lib/networth";

export interface Candidate {
  id: string;
  name: string;
}

interface Props {
  grants: ShareGrant[];
  candidates: Candidate[];
  /** The new design lists who sees your totals as a table. */
  proto?: boolean;
}

async function send(path: string, body: unknown, key: string): Promise<string | null> {
  const response = await fetch(`/api/v1${path}`, {
    method: "POST",
    credentials: "same-origin",
    headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken(), "Idempotency-Key": key },
    body: JSON.stringify(body),
  });
  if (response.ok) return null;
  const problem = (await response.json().catch(() => null)) as { title?: string; detail?: string } | null;
  return problem?.detail ?? problem?.title ?? "Couldn't save that. Check your connection and try again.";
}

/** Give someone a read-only view of your totals, or take it back. Sharing is yours to give and to
 * withdraw; what they see is only the headline totals. */
export function ShareManager({ grants, candidates, proto = false }: Props) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [chosen, setChosen] = useState("");
  const key = useRef(newIdempotencyKey());
  const names = new Map(candidates.map((c) => [c.id, c.name]));
  const shared = new Set(grants.map((g) => g.grantee_person_id));
  const open = candidates.filter((c) => !shared.has(c.id));

  async function act(path: string, body: unknown) {
    setBusy(true);
    setProblem(null);
    const error = await send(path, body, key.current);
    setBusy(false);
    if (error) {
      setProblem(error);
      return;
    }
    key.current = newIdempotencyKey();
    setChosen("");
    router.refresh();
  }

  return (
    <div className="space-y-4">
      {problem ? (
        <Alert tone="danger" title="That didn't work" live>
          {problem}
        </Alert>
      ) : null}
      <section aria-label="Who can see your totals" className="space-y-2">
        <h2 className="font-medium">Who can see your totals</h2>
        {grants.length === 0 ? (
          <p className="text-sm text-fg-secondary">Nobody yet. Only you can see your totals.</p>
        ) : proto ? (
          <ProtoTable
            caption="People who can see your totals"
            columns={[{ h: "Person" }, { h: "Sees" }, { h: "Action" }]}
            rows={grants.map((g) => [
              names.get(g.grantee_person_id) ?? "Someone in your household",
              "Totals only",
              <button key="a" type="button" className={BUTTON_SECONDARY} disabled={busy} onClick={() => act(`/dashboard/shares/${g.id}/withdraw`, {})}>
                Stop sharing<span className="sr-only"> with {names.get(g.grantee_person_id) ?? "this person"}</span>
              </button>,
            ])}
          />
        ) : (
          <ul className="space-y-2">
            {grants.map((g) => (
              <li key={g.id} className="flex flex-wrap items-center justify-between gap-2 text-sm">
                <span>
                  {names.get(g.grantee_person_id) ?? "Someone in your household"}
                  <span className="text-fg-secondary"> since {dateWords(g.granted_at.slice(0, 10))}</span>
                </span>
                <button
                  type="button"
                  className={BUTTON_SECONDARY}
                  disabled={busy}
                  onClick={() => act(`/dashboard/shares/${g.id}/withdraw`, {})}
                >
                  Stop sharing with {names.get(g.grantee_person_id) ?? "this person"}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>
      <form
        className="flex flex-wrap items-end gap-3"
        aria-label="Share with someone"
        onSubmit={(e) => {
          e.preventDefault();
          if (!chosen) {
            setProblem("Choose who to share with.");
            return;
          }
          void act("/dashboard/shares", { grantee_person_id: chosen });
        }}
      >
        <label className="space-y-1 text-sm">
          <span className="block text-fg-secondary">Share with</span>
          <select className={FIELD} value={chosen} onChange={(e) => setChosen(e.target.value)}>
            <option value="">Choose a person</option>
            {open.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className={BUTTON_PRIMARY} disabled={busy}>
          Share my totals
        </button>
      </form>
    </div>
  );
}
