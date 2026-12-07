import { Money } from "@/components/Money";
import { displayDate } from "@/lib/dates";
import { type CurrentValueView, valueWords } from "@/lib/assets";

/** An asset's value with its label. Unknown is shown as Unknown with the reason, never ₹0.00. */
export function ValueLabel({ value }: { value: CurrentValueView }) {
  if (value.unknown || !value.value) {
    return (
      <span>
        <Money value={null} />
        <span className="ml-2 text-sm text-fg-secondary">{value.reason ?? "No value is known."}</span>
      </span>
    );
  }
  return (
    <span>
      <Money value={value.value} />
      <span className="ml-2 text-sm text-fg-secondary">
        {valueWords(value)}
        {value.value_date ? `, as of ${displayDate(value.value_date)}` : ""}
        {value.stale ? ". This is out of date: add a new valuation." : ""}
      </span>
    </span>
  );
}
