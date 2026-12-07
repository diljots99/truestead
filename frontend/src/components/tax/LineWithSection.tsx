import { Money } from "@/components/Money";
import { statusWords, type TaxLine } from "@/lib/tax";

/** One figure with the section that governs it and where it came from. */
export function LineWithSection({ line }: { line: TaxLine }) {
  return (
    <li className="flex flex-wrap items-baseline justify-between gap-2 border-b border-line-subtle py-2 text-sm">
      <span>
        <span className="font-medium">{line.label}</span>
        {line.section_name ? <span className="text-fg-secondary"> · {line.section_name}</span> : null}
        <span className="ml-2 rounded-control border border-line-input px-1.5 text-xs">
          {statusWords(line.status)}
        </span>
        {line.projected ? (
          <span className="block text-xs text-fg-secondary">
            Includes <Money value={line.projected} /> projected for the rest of the year
          </span>
        ) : null}
        {line.available ? null : (
          <span className="block text-xs text-fg-secondary">Not available under this regime</span>
        )}
      </span>
      <Money value={line.amount} />
    </li>
  );
}
