"use client";

import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_SECONDARY } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

export interface DuplicateCandidate {
  id: string;
  obligation_a: string;
  obligation_b: string;
  reasons: string[];
}

export interface PendingChange {
  id: string;
  kind: string;
  state: string;
}

const KIND_WORDS: Record<string, string> = {
  create_obligation: "Add a bill",
  update_obligation: "Change a bill",
  create_coverage: "Cover several bills",
};

/** Two bills that look like the same one: merge them (the one managed elsewhere is kept) or leave both. */
export function DuplicateList({ candidates }: { candidates: DuplicateCandidate[] }) {
  const { send, problem } = useSend();
  if (candidates.length === 0) return <p className="text-fg-secondary">No duplicates found.</p>;
  return (
    <section aria-labelledby="dupes" className="space-y-2">
      <h2 id="dupes" className="text-xl font-semibold">
        Possible duplicates
      </h2>
      <FormProblem text={problem} />
      <ul className="space-y-2">
        {candidates.map((c) => (
          <li key={c.id} className="flex flex-wrap items-center gap-2">
            <span>{c.reasons.join(", ") || "These look alike."}</span>
            <button
              type="button"
              className={BUTTON_SECONDARY}
              onClick={() => void send("POST", `/duplicate-candidates/${c.id}/merge`)}
            >
              Merge them
            </button>
            <button
              type="button"
              className={BUTTON_SECONDARY}
              onClick={() => void send("POST", `/duplicate-candidates/${c.id}/dismiss`)}
            >
              Keep both
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** Changes the assistant has asked for that wait for your yes. */
export function PendingChanges({ changes }: { changes: PendingChange[] }) {
  const { send, problem } = useSend();
  const waiting = changes.filter((c) => c.state === "pending");
  if (waiting.length === 0) return <p className="text-fg-secondary">Nothing is waiting for you.</p>;
  return (
    <section aria-labelledby="pending" className="space-y-2">
      <h2 id="pending" className="text-xl font-semibold">
        Waiting for your yes
      </h2>
      <FormProblem text={problem} />
      <ul className="space-y-2">
        {waiting.map((c) => (
          <li key={c.id} className="flex flex-wrap items-center gap-2">
            <span>{KIND_WORDS[c.kind] ?? "A change"}</span>
            <button
              type="button"
              className={BUTTON_SECONDARY}
              onClick={() => void send("POST", `/connector/pending-changes/${c.id}/confirm`)}
            >
              Confirm
            </button>
            <button
              type="button"
              className={BUTTON_SECONDARY}
              onClick={() => void send("POST", `/connector/pending-changes/${c.id}/reject`)}
            >
              Reject
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
