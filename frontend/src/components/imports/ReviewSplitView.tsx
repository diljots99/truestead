"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { DocumentViewer, type PageOverlay } from "@/components/documents/DocumentViewer";
import { Money } from "@/components/Money";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { call, DUP_WORDS, type ExtractedLine, shortDate } from "@/lib/imports";

interface Match {
  id: string;
  line_id: string;
  state: string;
  entry_summary?: { date: string; description: string } | null;
}

interface Props {
  importId: string;
  documentId: string;
  lines: ExtractedLine[];
  matches: Match[];
  posted: boolean;
  /** Where the break is (1-based line number) so the row is marked. */
  breakOrdinal?: number | null;
}

/**
 * The original on one side, what was read on the other. Choosing a line draws its box on the page,
 * so the owner can check the number against the paper and correct it with a reason (FR-013, SC-008).
 * Stacks on a phone: lines first, the page below.
 */
export function ReviewSplitView({ importId, documentId, lines, matches, posted, breakOrdinal }: Props) {
  const router = useRouter();
  const [selected, setSelected] = useState<ExtractedLine | null>(null);
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const overlay: PageOverlay | null =
    selected?.location?.page && selected.location.bbox && selected.location.bbox.length === 4
      ? { page: selected.location.page, bbox: selected.location.bbox as [number, number, number, number] }
      : null;

  async function correct(target: ExtractedLine) {
    setBusy(true);
    setError(null);
    const result = await call(`/imports/${importId}/lines/${target.id}`, "PATCH", {
      reason,
      amount: { amount, currency: "INR" },
    });
    setBusy(false);
    if (!result.ok) setError(result.data.detail ?? "That correction was not saved.");
    else {
      setSelected(null);
      setReason("");
      router.refresh();
    }
  }

  async function decide(matchId: string, decision: "confirm" | "reject") {
    const result = await call(`/imports/${importId}/matches/bulk`, "POST", {
      decisions: [{ match_id: matchId, decision }],
    });
    if (!result.ok) setError(result.data.detail ?? "That decision was not saved.");
    else router.refresh();
  }

  const matchOf = (lineId: string) => matches.find((m) => m.line_id === lineId && m.state === "proposed");

  return (
    <section aria-labelledby="lines-title" className="grid gap-4 lg:grid-cols-2">
      <div className="min-w-0 space-y-2">
        <h2 id="lines-title" className="text-lg font-semibold">
          What was read ({lines.length} lines)
        </h2>
        <div className="max-h-[70vh] overflow-auto rounded-card border border-line-subtle bg-surface">
          <table className="w-full text-left text-sm">
            <caption className="sr-only">Lines read from the statement</caption>
            <thead className="sticky top-0 bg-surface-sunken">
              <tr>
                <th scope="col" className="p-2">
                  #
                </th>
                <th scope="col" className="p-2">
                  Date
                </th>
                <th scope="col" className="p-2">
                  Narration
                </th>
                <th scope="col" className="p-2 text-right">
                  Amount
                </th>
                <th scope="col" className="p-2">
                  Status
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line-subtle">
              {lines.map((l) => {
                const match = matchOf(l.id);
                return (
                  <tr key={l.id} className={selected?.id === l.id ? "bg-selected" : ""}>
                    <td className="p-2">
                      <button
                        type="button"
                        className="underline"
                        aria-pressed={selected?.id === l.id}
                        onClick={() => {
                          setSelected(l);
                          setAmount(l.amount.amount);
                        }}
                      >
                        {l.ordinal}
                      </button>
                      {breakOrdinal === l.ordinal && (
                        <span className="ml-1 text-danger-fg"> Breaks here</span>
                      )}
                    </td>
                    <td className="p-2 whitespace-nowrap">{shortDate(l.line_date)}</td>
                    <td className="p-2">
                      <span>{l.narration}</span>
                      {l.upi && (
                        <span className="block text-xs text-fg-secondary">
                          {l.upi.payee ? `Paid to ${l.upi.payee}` : "UPI"}
                          {l.upi.vpa ? ` · ${l.upi.vpa}` : ""}
                          {l.upi.rrn ? ` · ref ${l.upi.rrn}` : ""}
                        </span>
                      )}
                      {match?.entry_summary && (
                        <span className="mt-1 block text-xs">
                          Looks like your entry “{match.entry_summary.description}” on{" "}
                          {shortDate(match.entry_summary.date)}.{" "}
                          <button
                            type="button"
                            className="underline"
                            onClick={() => void decide(match.id, "confirm")}
                          >
                            It is the same
                          </button>
                          {" · "}
                          <button
                            type="button"
                            className="underline"
                            onClick={() => void decide(match.id, "reject")}
                          >
                            It is a different payment
                          </button>
                        </span>
                      )}
                    </td>
                    <td className="p-2 text-right">
                      <Money value={l.amount} flow={l.direction === "credit" ? "in" : "out"} />
                    </td>
                    <td className="p-2">
                      {DUP_WORDS[l.dup_status] ?? l.dup_status}
                      {l.corrected ? " · corrected" : ""}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {selected && !posted && (
          <form
            className="space-y-2 rounded-card border border-line-subtle bg-surface p-3"
            onSubmit={(e) => {
              e.preventDefault();
              void correct(selected);
            }}
          >
            <h3 className="font-semibold">Correct line {selected.ordinal}</h3>
            <label className="block text-sm">
              Amount
              <input
                className={FIELD}
                inputMode="decimal"
                value={amount}
                onChange={(e) => setAmount(e.target.value)}
              />
            </label>
            <label className="block text-sm">
              Why is it being corrected?
              <input className={FIELD} value={reason} onChange={(e) => setReason(e.target.value)} />
            </label>
            <div className="flex gap-2">
              <button type="submit" className={BUTTON_PRIMARY} disabled={busy || !reason.trim() || !amount}>
                Save correction
              </button>
              <button type="button" className={BUTTON_SECONDARY} onClick={() => setSelected(null)}>
                Cancel
              </button>
            </div>
          </form>
        )}
        {error && (
          <p role="alert" className="text-sm text-danger-fg">
            {error}
          </p>
        )}
      </div>
      <div className="min-w-0 space-y-2">
        <h2 className="text-lg font-semibold">The original</h2>
        <DocumentViewer documentId={documentId} title="Statement" overlay={overlay} />
      </div>
    </section>
  );
}
