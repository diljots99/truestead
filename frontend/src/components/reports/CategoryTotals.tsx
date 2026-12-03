import Link from "next/link";

import { Money } from "@/components/Money";
import type { ApiMoney } from "@/lib/format/money";

export interface CategoryTotalRow {
  category_id: string;
  name: string;
  kind: string;
  is_uncategorised?: boolean;
  total: ApiMoney;
}

/** The API names the fallback category "Uncategorised"; a flag wins when it is sent. */
function isUncategorised(r: CategoryTotalRow): boolean {
  return r.is_uncategorised ?? r.name === "Uncategorised";
}

const KIND_TITLES: Record<string, string> = { expense: "Spending", income: "Income" };

/**
 * Totals by category. Money not yet categorised is always its own labelled row with a way to
 * categorise it, never folded into another total (FR-009, SC-009).
 */
export function CategoryTotals({ rows }: { rows: CategoryTotalRow[] }) {
  if (rows.length === 0) return <p className="text-fg-secondary">No spending or income in this period.</p>;
  return (
    <div className="space-y-6">
      {["expense", "income"].map((kind) => {
        const group = rows.filter((r) => r.kind === kind);
        if (group.length === 0) return null;
        return (
          <section key={kind} className="space-y-2">
            <h2 className="text-lg font-semibold">{KIND_TITLES[kind]}</h2>
            <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
              {group.map((r) => (
                <li
                  key={r.category_id}
                  className="flex flex-wrap items-center justify-between gap-2 px-4 py-2"
                >
                  <span>
                    {isUncategorised(r) ? "Uncategorised (not yet categorised)" : r.name}
                    {isUncategorised(r) ? (
                      <>
                        {" · "}
                        <Link href="/triage" className="underline">
                          Categorise now
                        </Link>
                      </>
                    ) : null}
                  </span>
                  <Money value={r.total} flow={kind === "income" ? "in" : "out"} />
                </li>
              ))}
            </ul>
          </section>
        );
      })}
    </div>
  );
}
