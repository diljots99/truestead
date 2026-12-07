import Decimal from "decimal.js";
import { Clock } from "lucide-react";

import { formatMoney } from "@/lib/format/money";
import { BUCKETS, bucketWords, inr } from "@/lib/properties";
import type { Bucket } from "@/lib/properties";

/** Overdue rent by age. Each bucket has an icon and words, so meaning never rests on colour. */
export function ArrearsAgeing({ buckets }: { buckets: Record<Bucket, string> }) {
  const total = BUCKETS.reduce((sum, b) => sum.plus(buckets[b] ?? "0"), new Decimal(0));
  if (total.isZero()) {
    return <p className="text-fg-secondary">Nothing overdue.</p>;
  }
  return (
    <table className="w-full text-left text-sm">
      <caption className="sr-only">Overdue rent by how late it is</caption>
      <thead>
        <tr className="text-fg-secondary">
          <th scope="col" className="py-1 font-medium">How late</th>
          <th scope="col" className="py-1 text-right font-medium">Amount owed</th>
        </tr>
      </thead>
      <tbody>
        {BUCKETS.map((b) => (
          <tr key={b} className="border-t border-line-input">
            <th scope="row" className="flex items-center gap-2 py-2 font-normal">
              <Clock aria-hidden="true" className="size-4 text-fg-secondary" />
              {bucketWords(b)}
            </th>
            <td className="py-2 text-right tabular-nums">{formatMoney(inr(buckets[b] ?? "0")).text}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
