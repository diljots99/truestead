"use client";

import { useState } from "react";

import type { CategoryChoice } from "@/lib/f05";
import { LearnRulePrompt, type ProposalView } from "./LearnRulePrompt";

/** Every proposed rule waiting for you, newest first. */
export function ProposalsList({ initial, categories }: { initial: ProposalView[]; categories: CategoryChoice[] }) {
  const [items, setItems] = useState(initial);
  if (items.length === 0) {
    return (
      <div className="rounded-card border border-line-subtle bg-surface p-6">
        <h2 className="text-xl font-semibold">No proposed rules</h2>
        <p className="text-fg-secondary">When you change the same payee&apos;s category more than once, a rule appears here.</p>
      </div>
    );
  }
  return (
    <ul className="space-y-3">
      {items.map((p) => (
        <li key={p.id}>
          <LearnRulePrompt
            proposal={p}
            categoryName={categories.find((c) => c.category_id === p.category_id)?.name ?? "this category"}
            onResolved={() => setItems((all) => all.filter((x) => x.id !== p.id))}
          />
        </li>
      ))}
    </ul>
  );
}
