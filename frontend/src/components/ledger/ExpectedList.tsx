"use client";

import { CalendarClock, CheckCircle2, CircleSlash, TriangleAlert } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";
import { displayDate } from "@/lib/dates";

type Expected = components["schemas"]["ExpectedEntry"];

const STATE = {
  upcoming: { label: "Upcoming", icon: CalendarClock },
  overdue: { label: "Overdue: not matched yet", icon: TriangleAlert },
  fulfilled: { label: "Matched", icon: CheckCircle2 },
  skipped: { label: "Skipped", icon: CircleSlash },
} as const;

interface Candidate {
  id: string;
  label: string;
}

/**
 * Expected entries are plans, not facts: each row says "Expected", an unknown amount reads
 * "Unknown", and matching one to a recorded payment posts nothing new (F01 US6).
 */
export function ExpectedList({ rows }: { rows: Expected[] }) {
  const router = useRouter();
  const [matching, setMatching] = useState<string | null>(null);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [chosen, setChosen] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  async function openMatch(id: string) {
    setProblem(null);
    const { data, error } = await api.GET("/entries", { params: { query: { state: "posted" } } });
    if (error || !data) {
      setProblem(problemText(error, "Couldn't load your recent entries. Try again in a moment."));
      return;
    }
    setCandidates(
      (data.results ?? []).map((e) => ({
        id: e.id as string,
        label: `${e.date ? displayDate(e.date) : ""}: ${e.plain_summary ?? e.description ?? "Entry"}`,
      })),
    );
    setChosen("");
    setMatching(id);
  }

  async function confirm(id: string) {
    if (!chosen) {
      setProblem("Choose the payment this matches.");
      return;
    }
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST("/expected-entries/{expectedId}/confirm", {
      params: { path: { expectedId: id }, header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { entry_id: chosen },
    });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't match it. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    setMatching(null);
    router.refresh();
  }

  async function skip(id: string) {
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST("/expected-entries/{expectedId}/skip", {
      params: { path: { expectedId: id }, header: { "Idempotency-Key": newIdempotencyKey() } },
      headers: { "X-CSRFToken": csrfToken() },
    });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't skip it. Check your connection and try again."));
      return;
    }
    router.refresh();
  }

  if (rows.length === 0) {
    return (
      <p className="text-fg-secondary">Nothing expected yet. Add a recurring item to see what is coming.</p>
    );
  }
  return (
    <div className="space-y-3">
      {problem ? (
        <Alert tone="danger" title="Not done" live>
          {problem}
        </Alert>
      ) : null}
      <ul className="divide-y divide-line-subtle">
        {rows.map((row) => {
          const info = STATE[(row.state ?? "upcoming") as keyof typeof STATE];
          const Icon = info.icon;
          const open = row.state === "upcoming" || row.state === "overdue";
          return (
            <li key={row.id} className="space-y-2 py-3">
              <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                <span className="font-medium">{row.name}</span>
                <span className="text-sm text-fg-muted">
                  Expected {row.occurrence_date ? displayDate(row.occurrence_date) : ""}
                </span>
                <span className="inline-flex items-center gap-1 rounded-badge border border-line-subtle px-2 text-xs">
                  <Icon aria-hidden="true" className="size-3.5" />
                  {info.label}
                </span>
                <span className="ml-auto text-right">
                  <Money value={row.expected_amount} />
                </span>
              </div>
              {row.state === "fulfilled" && row.difference && row.difference.amount !== "0.00" ? (
                <p className="text-sm text-fg-secondary">
                  Actual was <Money value={row.difference} flow="in" /> against what was expected.
                </p>
              ) : null}
              {open && matching !== row.id ? (
                <div className="flex gap-2">
                  <button
                    type="button"
                    className={BUTTON_SECONDARY}
                    onClick={() => void openMatch(row.id as string)}
                  >
                    Match to a payment
                  </button>
                  <button
                    type="button"
                    className={BUTTON_SECONDARY}
                    disabled={busy}
                    onClick={() => void skip(row.id as string)}
                  >
                    Skip this one
                  </button>
                </div>
              ) : null}
              {matching === row.id ? (
                <div className="flex flex-wrap items-end gap-2">
                  <div className="min-w-64 flex-1 space-y-1">
                    <label htmlFor={`match-${row.id}`} className="block text-sm font-medium">
                      Recorded payment
                    </label>
                    <select
                      id={`match-${row.id}`}
                      value={chosen}
                      onChange={(e) => setChosen(e.target.value)}
                      className={FIELD}
                    >
                      <option value="">Choose one</option>
                      {candidates.map((c) => (
                        <option key={c.id} value={c.id}>
                          {c.label}
                        </option>
                      ))}
                    </select>
                  </div>
                  <button
                    type="button"
                    disabled={busy}
                    className={BUTTON_PRIMARY}
                    onClick={() => void confirm(row.id as string)}
                  >
                    Confirm match
                  </button>
                  <button type="button" className={BUTTON_SECONDARY} onClick={() => setMatching(null)}>
                    Cancel
                  </button>
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
