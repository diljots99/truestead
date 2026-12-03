"use client";

import { ArrowDown, ArrowUp } from "lucide-react";
import { useState } from "react";

import { f05 } from "@/lib/f05";

export interface OrderRule {
  id: string;
  name: string;
}

/**
 * Put rules in the order you want them tried. Moving a rule up or down saves straight away and
 * pins the order; rules you never move keep choosing by how specific they are.
 */
export function RuleOrder({ rules }: { rules: OrderRule[] }) {
  const [order, setOrder] = useState(rules);
  const [error, setError] = useState<string | null>(null);

  async function move(index: number, by: -1 | 1) {
    const next = [...order];
    [next[index], next[index + by]] = [next[index + by], next[index]];
    const result = await f05("PUT", "/categorisation/rules/order", { rule_ids: next.map((r) => r.id) }, "Couldn't save the order. Try again.");
    if (result.ok) {
      setOrder(next);
      setError(null);
    } else setError(result.message);
  }

  return (
    <div className="space-y-2">
      {error ? (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      ) : null}
      <ol className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
        {order.map((r, i) => (
          <li key={r.id} className="flex items-center gap-2 px-4 py-2">
            <span className="flex-1">{r.name}</span>
            <button
              type="button"
              aria-label={`Move ${r.name} up`}
              disabled={i === 0}
              onClick={() => void move(i, -1)}
              className="min-h-10 min-w-10 rounded-control border border-line-input disabled:opacity-50"
            >
              <ArrowUp aria-hidden="true" className="mx-auto size-4" />
            </button>
            <button
              type="button"
              aria-label={`Move ${r.name} down`}
              disabled={i === order.length - 1}
              onClick={() => void move(i, 1)}
              className="min-h-10 min-w-10 rounded-control border border-line-input disabled:opacity-50"
            >
              <ArrowDown aria-hidden="true" className="mx-auto size-4" />
            </button>
          </li>
        ))}
      </ol>
    </div>
  );
}
