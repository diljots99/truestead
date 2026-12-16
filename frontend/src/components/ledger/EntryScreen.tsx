"use client";

import Decimal from "decimal.js";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { type ReactNode, useRef, useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { BackLink, KeyValue, PageHeader, SectionCard, StatusChip } from "@/components/ui/Page";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { CategoryOption } from "@/lib/categories";
import { problemText } from "@/lib/categories";
import { displayDate } from "@/lib/dates";
import { type ApiMoney, parseAmountInput } from "@/lib/format/money";

export interface EntryFactsView {
  id: string;
  kind: string;
  date: string;
  title: string;
  description: string;
  /** The money side of the entry, or null when there is no single one. */
  amount: ApiMoney | null;
  flow: "in" | "out" | undefined;
  accountName: string;
  accountId: string;
  /** The category line, for income and expense entries. */
  lineNo: number | null;
  categoryId: string;
  categoryName: string;
  payeeName: string | null;
  corrected: boolean;
  draft: boolean;
  /** Already reversed, or itself a reversal: nothing left to correct. */
  settled: boolean;
  locked: boolean;
}

interface Props {
  entry: EntryFactsView;
  categories: CategoryOption[];
  uncategorised?: { expense: string; income: string };
  /** Linked entries, note, attachments, journal lines and history. */
  children?: ReactNode;
}

/** The prototype's one-transaction screen: the facts on the left, "Correct this entry" on the right. */
export function EntryScreen({ entry, categories, uncategorised, children }: Props) {
  return (
    <div className="space-y-4">
      <BackLink href="/transactions">← Transactions</BackLink>
      <PageHeader
        title={entry.title}
        description={[entry.date ? displayDate(entry.date) : "", entry.accountName].filter(Boolean).join(" · ")}
      />
      {entry.draft ? (
        <Alert tone="info" title="Draft">
          Not counted in any balance until it is posted.
        </Alert>
      ) : null}
      {entry.settled ? (
        <Alert tone="info" title={entry.kind === "reversal" ? "This is a reversal" : "Corrected"}>
          {entry.kind === "reversal"
            ? "It cancels the entry it reverses, so neither counts."
            : "This entry was reversed and no longer counts. It stays here for the record."}
        </Alert>
      ) : null}
      <div className="grid items-start gap-4 lg:grid-cols-2">
        <section aria-label="What happened" className="space-y-3 rounded-card border border-line-subtle bg-surface p-4">
          {entry.amount ? (
            <p className="font-serif text-3xl font-semibold">
              <Money value={entry.amount} flow={entry.flow} />
            </p>
          ) : null}
          <KeyValue
            rows={[
              ["Category", entry.categoryName || "Needs a category"],
              ...(entry.payeeName ? ([["With", entry.payeeName]] as [string, ReactNode][]) : []),
              [
                "How we know",
                <StatusChip key="s" tone="info">
                  {entry.corrected ? "Corrected by you" : "Recorded"}
                </StatusChip>,
              ],
            ]}
          />
        </section>
        {!entry.draft && !entry.settled ? (
          <SectionCard title="Correct this entry">
            {entry.locked ? (
              <Alert tone="warning" title="This month is locked">
                Unlock it in{" "}
                <Link href="/settings/periods" className="underline">
                  Settings
                </Link>{" "}
                to make changes.
              </Alert>
            ) : (
              <CorrectForm entry={entry} categories={categories} uncategorised={uncategorised} />
            )}
          </SectionCard>
        ) : null}
      </div>
      {children}
    </div>
  );
}

function CorrectForm({ entry, categories, uncategorised }: Omit<Props, "children">) {
  const router = useRouter();
  const canReplace = (entry.kind === "expense" || entry.kind === "income") && entry.lineNo !== null && entry.amount !== null;
  const options = categories.filter((c) => c.kind === entry.kind && c.active);
  const [description, setDescription] = useState(entry.description);
  const [categoryId, setCategoryId] = useState(entry.categoryId);
  const [split, setSplit] = useState("");
  const [splitCategory, setSplitCategory] = useState(options[0]?.id ?? "");
  const [problem, setProblem] = useState<string | null>(null);
  const [said, setSaid] = useState("");
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  async function correct(reason: string, replacement?: Record<string, unknown>) {
    setBusy(true);
    const { data, error } = await api.POST("/entries/{entryId}/corrections", {
      params: { path: { entryId: entry.id }, header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { reason, ...(replacement ? { replacement: replacement as never } : {}) },
    });
    setBusy(false);
    if (error || !data) {
      setProblem(problemText(error, "Couldn't correct this. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    const next = (data as { replacement?: { id?: string } | null }).replacement?.id;
    router.push(next ? `/entries/${next}` : "/transactions");
    router.refresh();
  }

  async function recategorise(to: string) {
    setBusy(true);
    const { error } = await api.POST("/category-tags", {
      params: { header: { "Idempotency-Key": newIdempotencyKey() } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { items: [{ entry_id: entry.id, line_no: entry.lineNo!, category_id: to }] },
    });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't change the category. Try again."));
      return;
    }
    setSaid("Correction saved.");
    router.refresh();
  }

  async function save() {
    setProblem(null);
    setSaid("");
    const text = description.trim();
    if (!text) {
      setProblem("Add a description.");
      return;
    }
    const total = entry.amount!.amount;
    let part: string | null = null;
    if (split.trim()) {
      part = parseAmountInput(split);
      if (!part || !new Decimal(part).gt(0) || !new Decimal(part).lt(total)) {
        setProblem("Enter a split amount less than the whole payment.");
        return;
      }
    }
    if (!part && text === entry.description.trim()) {
      const to = categoryId || (entry.kind === "income" ? uncategorised?.income : uncategorised?.expense);
      if (categoryId === entry.categoryId || !to) {
        setSaid("Nothing to change.");
        return;
      }
      await recategorise(to);
      return;
    }
    const currency = entry.amount!.currency;
    const money = (amount: string) => ({ amount, currency });
    const category = (id: string) => (id ? { category_id: id } : {});
    await correct("Corrected on the transaction screen", {
      kind: part ? "split" : entry.kind,
      date: entry.date,
      description: text,
      amount: money(total),
      ...(entry.kind === "income" ? { to_account_id: entry.accountId } : { from_account_id: entry.accountId }),
      ...(part
        ? {
            parts: [
              { amount: money(new Decimal(total).minus(part).toFixed(2)), ...category(categoryId) },
              { amount: money(part), ...category(splitCategory) },
            ],
          }
        : category(categoryId)),
      post: true,
    });
  }

  return (
    <form
      noValidate
      className="space-y-3"
      onSubmit={(e) => {
        e.preventDefault();
        void save();
      }}
    >
      {problem ? (
        <Alert tone="danger" title="Nothing was changed" live>
          {problem}
        </Alert>
      ) : null}
      {canReplace ? (
        <>
          <div className="space-y-1">
            <label htmlFor="correct-desc" className="block text-sm font-medium">
              Description
            </label>
            <input id="correct-desc" className={FIELD} maxLength={500} value={description} onChange={(e) => setDescription(e.target.value)} />
          </div>
          <div className="space-y-1">
            <label htmlFor="correct-cat" className="block text-sm font-medium">
              Category
            </label>
            <select id="correct-cat" className={FIELD} value={categoryId} onChange={(e) => setCategoryId(e.target.value)}>
              <option value="">Decide later</option>
              {options.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </div>
          {entry.kind === "expense" ? (
            <>
              <div className="space-y-1">
                <label htmlFor="correct-split" className="block text-sm font-medium">
                  Split part of it into another category (amount, optional)
                </label>
                <input id="correct-split" className={FIELD} inputMode="decimal" value={split} onChange={(e) => setSplit(e.target.value)} />
              </div>
              <div className="space-y-1">
                <label htmlFor="correct-split-cat" className="block text-sm font-medium">
                  Category for that part
                </label>
                <select id="correct-split-cat" className={FIELD} value={splitCategory} onChange={(e) => setSplitCategory(e.target.value)}>
                  {options.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
              </div>
            </>
          ) : null}
        </>
      ) : (
        <p className="text-sm text-fg-secondary">
          This kind of entry can only be removed here. Record the right one again afterwards.
        </p>
      )}
      <p className="text-sm text-fg-secondary">The original stays in the history. Corrections never overwrite it.</p>
      <p role="status" className="text-sm text-fg-secondary">
        {said}
      </p>
      <div className="flex flex-wrap gap-2">
        {canReplace ? (
          <button type="submit" className={BUTTON_PRIMARY} disabled={busy}>
            Save correction
          </button>
        ) : null}
        <button type="button" className={BUTTON_SECONDARY} disabled={busy} onClick={() => void correct("Removed on the transaction screen")}>
          Remove entry
        </button>
      </div>
    </form>
  );
}
