"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";
import { type SoaView, loansPost } from "@/lib/loans";

interface Match {
  id: string;
  row_id: string;
  entry_id: string | null;
  difference_kind: string | null;
}

/** Match a lender statement's rows to your payments, then confirm the ones that agree. */
export function SoaReconcilePanel({ soa }: { soa: SoaView }) {
  const [matches, setMatches] = useState<Match[] | null>(null);
  const [picked, setPicked] = useState<string[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);

  async function propose() {
    const out = await loansPost<{ results: Match[] }>(
      `/soas/${soa.id}/matches/propose`,
      {},
      fetch,
      csrfToken(),
    );
    setProblem(out.problem);
    if (out.data) {
      setMatches(out.data.results);
      setPicked(out.data.results.filter((m) => m.entry_id).map((m) => m.id));
    }
  }

  async function confirm() {
    const out = await loansPost<{ reconciled: boolean }>(
      `/soas/${soa.id}/matches/confirm`,
      { match_ids: picked },
      fetch,
      csrfToken(),
    );
    setProblem(out.problem);
    if (out.data)
      setMessage(
        out.data.reconciled
          ? "Reconciled: the statement agrees with your records."
          : "Confirmed. Some rows still need a decision.",
      );
  }

  return (
    <div className="space-y-4">
      <p>
        {soa.period_start} to {soa.period_end}: closing principal <Money value={soa.closing_principal} />
      </p>
      {soa.rate_change_flag ? (
        <Alert tone="warning" title="The rate may have changed">
          The interest on this statement implies {soa.implied_rate}%, which differs from the rate you
          recorded.
        </Alert>
      ) : null}
      {matches === null ? (
        <button type="button" className={BUTTON_PRIMARY} onClick={propose}>
          Match rows to payments
        </button>
      ) : (
        <>
          <ul className="space-y-1">
            {matches.map((m) => (
              <li key={m.id}>
                {m.entry_id ? (
                  <label>
                    <input
                      type="checkbox"
                      checked={picked.includes(m.id)}
                      onChange={(e) =>
                        setPicked(e.target.checked ? [...picked, m.id] : picked.filter((p) => p !== m.id))
                      }
                    />{" "}
                    Row {soa.rows.find((r) => r.id === m.row_id)?.row_no ?? "?"} matches a payment
                  </label>
                ) : (
                  <span>
                    Row {soa.rows.find((r) => r.id === m.row_id)?.row_no ?? "?"} has no payment recorded. How
                    was it paid?
                  </span>
                )}
              </li>
            ))}
          </ul>
          <button type="button" className={BUTTON_PRIMARY} onClick={confirm}>
            Confirm selected
          </button>
        </>
      )}
      {message ? <Alert tone="success" title={message} live /> : null}
      {problem ? (
        <Alert tone="danger" title="Couldn't do that" live>
          {problem}
        </Alert>
      ) : null}
    </div>
  );
}
