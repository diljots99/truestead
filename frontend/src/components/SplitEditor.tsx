"use client";

import Decimal from "decimal.js";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { CategoryOption } from "@/lib/categories";
import { problemText } from "@/lib/categories";
import { parseAmountInput, unplaced } from "@/lib/format/money";

export interface PersonOption {
  id: string;
  display_name: string;
}

interface Part {
  amount: string;
  category: string;
  owedBy: string;
}

const BLANK: Part = { amount: "", category: "", owedBy: "" };

/** Split one payment across categories or people (F01 US4). Parts must add up to the total. */
export function SplitEditor({
  accounts,
  categories,
  people,
  today,
  proto = false,
}: {
  accounts: { id: string; name: string; type: string }[];
  categories: CategoryOption[];
  people: PersonOption[];
  today: string;
  /** The new design's wording and field order (specs/026); the fields and the request are the same. */
  proto?: boolean;
}) {
  const router = useRouter();
  const [totalText, setTotalText] = useState("");
  const [parts, setParts] = useState<Part[]>([{ ...BLANK }, { ...BLANK }]);
  const [extraPaisa, setExtraPaisa] = useState<number | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  const total = parseAmountInput(totalText);
  const left = total ? unplaced(total, parts.map((p) => p.amount)) : null;
  const money = accounts.filter((a) => a.type === "asset" || a.type === "liability");
  const expenseCategories = categories.filter((c) => c.kind === "expense" && c.active);

  function change(index: number, patch: Partial<Part>) {
    setParts((rows) => rows.map((row, i) => (i === index ? { ...row, ...patch } : row)));
    setExtraPaisa(null);
  }

  async function shareEvenly() {
    if (!total) {
      setProblem("Enter the total first, like 3,200.");
      return;
    }
    setProblem(null);
    const { data, error } = await api.GET("/transactions/split-preview", {
      params: { query: { amount: total, count: parts.length } },
    });
    if (error || !data) {
      setProblem(problemText(error, "Couldn't share the amount. Check your connection and try again."));
      return;
    }
    setParts((rows) => rows.map((row, i) => ({ ...row, amount: data.parts?.[i]?.amount ?? row.amount })));
    setExtraPaisa(data.adjusted_index ?? null);
  }

  async function submit(form: HTMLFormElement) {
    if (!total) {
      setProblem("Enter the total, like 3,200.");
      return;
    }
    const filled = parts.map((p) => ({ ...p, parsed: parseAmountInput(p.amount) }));
    if (filled.some((p) => !p.parsed)) {
      setProblem("Every part needs an amount, like 500.");
      return;
    }
    const data = new FormData(form);
    setBusy(true);
    setProblem(null);
    const { data: entry, error } = await api.POST("/transactions", {
      params: { header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        kind: "split",
        date: String(data.get("date")),
        description: String(data.get("description")),
        amount: { amount: total, currency: "INR" },
        from_account_id: String(data.get("account")),
        parts: filled.map((p) => ({
          amount: { amount: p.parsed as string, currency: "INR" }, // every part was checked above
          ...(p.owedBy ? { owed_by_person_id: p.owedBy } : p.category ? { category_id: p.category } : {}),
        })),
        post: true,
      },
    });
    setBusy(false);
    if (error || !entry) {
      setProblem(problemText(error, "Couldn't record this. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    router.push(`/entries/${entry.id}`);
  }

  const amountField = (part: Part, index: number) => (
    <div className="space-y-1">
      <label htmlFor={`part-amount-${index}`} className="block text-sm">
        Part {index + 1} amount{proto ? " (₹)" : ""}
      </label>
      <input
        id={`part-amount-${index}`}
        inputMode="decimal"
        autoComplete="off"
        placeholder="0.00"
        value={part.amount}
        onChange={(e) => change(index, { amount: e.target.value })}
        className={`${FIELD} tabular text-right`}
      />
      {extraPaisa === index ? (
        <p className="text-xs text-fg-secondary">Carries the extra paisa so the parts add up.</p>
      ) : null}
    </div>
  );

  const categoryField = (part: Part, index: number) => (
    <div className="space-y-1">
      <label htmlFor={`part-category-${index}`} className="block text-sm">
        Part {index + 1} category
      </label>
      <select
        id={`part-category-${index}`}
        value={part.category}
        disabled={Boolean(part.owedBy)}
        onChange={(e) => change(index, { category: e.target.value })}
        className={FIELD}
      >
        <option value="">Uncategorised: decide later</option>
        {expenseCategories.map((c) => (
          <option key={c.id} value={c.id}>
            {c.name}
          </option>
        ))}
      </select>
    </div>
  );

  const balanced = left === "0.00";
  const money2 = (amount: string) => <Money value={{ amount, currency: "INR" }} />;
  return (
    <form
      className="max-w-reading space-y-5"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
    >
      {problem ? (
        <Alert tone="danger" title="Not recorded" live>
          {problem}
        </Alert>
      ) : null}

      <div className="space-y-1">
        <label htmlFor="split-total" className="block text-sm font-medium">
          {proto ? "Total paid (₹)" : "Total paid"}
        </label>
        <input
          id="split-total"
          inputMode="decimal"
          autoComplete="off"
          placeholder="0.00"
          value={totalText}
          onChange={(e) => {
            setTotalText(e.target.value);
            setExtraPaisa(null);
          }}
          className={`${FIELD} tabular text-right`}
        />
      </div>

      <div className="space-y-1">
        <label htmlFor="split-account" className="block text-sm font-medium">
          Paid from
        </label>
        <select id="split-account" name="account" className={FIELD}>
          {money.map((a) => (
            <option key={a.id} value={a.id}>
              {a.name}
            </option>
          ))}
        </select>
      </div>

      <fieldset className="space-y-3">
        <legend className="text-sm font-medium">Parts</legend>
        {parts.map((part, index) => (
          <div key={index} className="grid gap-2 rounded-card border border-line-subtle p-3 sm:grid-cols-3">
            {proto ? categoryField(part, index) : amountField(part, index)}
            {proto ? amountField(part, index) : categoryField(part, index)}
            <div className="space-y-1">
              <label htmlFor={`part-owed-${index}`} className="block text-sm">
                Part {index + 1} owed back by
              </label>
              <select
                id={`part-owed-${index}`}
                value={part.owedBy}
                onChange={(e) => change(index, { owedBy: e.target.value, category: "" })}
                className={FIELD}
              >
                <option value="">Nobody: it&apos;s my spending</option>
                {people.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.display_name}
                  </option>
                ))}
              </select>
            </div>
          </div>
        ))}
        <div className="flex flex-wrap gap-3">
          <button type="button" onClick={() => setParts((rows) => [...rows, { ...BLANK }])} className={BUTTON_SECONDARY}>
            Add a part
          </button>
          <button type="button" onClick={() => void shareEvenly()} className={BUTTON_SECONDARY}>
            Share evenly
          </button>
        </div>
      </fieldset>

      <p role="status" className="text-sm">
        {left === null ? (
          "Enter the total to see how much is left to place."
        ) : balanced ? (
          "Everything is placed. The parts add up to the total."
        ) : proto ? (
          <>
            The parts total {money2(new Decimal(total as string).minus(left).toFixed(2))}; the payment is{" "}
            {money2(total as string)}. They must be equal.
          </>
        ) : left.startsWith("-") ? (
          <>
            The parts add up to <Money value={{ amount: left.slice(1), currency: "INR" }} /> more than the total.
          </>
        ) : (
          <>
            Still to place: <Money value={{ amount: left, currency: "INR" }} />
          </>
        )}
      </p>

      <div className="space-y-1">
        <label htmlFor="split-date" className="block text-sm font-medium">
          Date
        </label>
        <input id="split-date" name="date" type="date" defaultValue={today} max={today} className={FIELD} />
      </div>
      <div className="space-y-1">
        <label htmlFor="split-description" className="block text-sm font-medium">
          Note <span className="font-normal text-fg-muted">(optional)</span>
        </label>
        <input id="split-description" name="description" maxLength={500} className={FIELD} />
      </div>
      <button type="submit" disabled={busy || !balanced} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
        {busy ? "Recording…" : proto ? "Record split" : "Record split payment"}
      </button>
    </form>
  );
}
