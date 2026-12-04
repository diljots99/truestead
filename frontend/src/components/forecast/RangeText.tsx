import { Money } from "@/components/Money";
import { type Range } from "@/lib/forecast";
import { formatMoney } from "@/lib/format/money";

/** An amount with the range it could land in. The range is words, so it never rests on colour. */
export function RangeText({ range, estimate = true }: { range: Range; estimate?: boolean }) {
  const same = range.low.amount === range.high.amount;
  return (
    <span>
      <Money value={range.expected} />
      {estimate ? <span className="text-fg-secondary"> (estimate)</span> : null}
      {same ? null : (
        <span className="block text-sm text-fg-secondary">
          Could be {formatMoney(range.low).text} to {formatMoney(range.high).text}
        </span>
      )}
    </span>
  );
}
