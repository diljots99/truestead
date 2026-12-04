import type { Assumption } from "@/lib/goals";

/** Every estimate lists what it assumed, so the number is never shown alone. */
export function AssumptionsList({ assumptions }: { assumptions: Assumption[] }) {
  return (
    <details className="text-sm">
      <summary className="cursor-pointer font-medium">What this assumes ({assumptions.length})</summary>
      <ul className="mt-2 list-disc space-y-1 pl-5 text-fg-secondary">
        {assumptions.map((a, i) => (
          <li key={`${a.kind}-${i}`}>
            {a.text || `${a.subject}: ${a.value ?? "unknown"} (${a.origin})`}
          </li>
        ))}
      </ul>
    </details>
  );
}
