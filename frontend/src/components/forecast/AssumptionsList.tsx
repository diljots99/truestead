import { type Assumption } from "@/lib/forecast";
import { dateWords } from "@/lib/networth";

const GROUPS: Record<string, string> = {
  balance: "Starting balances",
  income: "Money coming in",
  obligation: "Bills and payments",
  spending: "Everyday spending",
  method: "How it is worked out",
};

/** Every assumption behind the numbers, grouped, in plain language. */
export function AssumptionsList({ assumptions }: { assumptions: Assumption[] }) {
  if (assumptions.length === 0) {
    return <p className="text-sm text-fg-secondary">There are no assumptions to list yet.</p>;
  }
  const kinds = [...new Set(assumptions.map((a) => a.kind))];
  return (
    <div className="space-y-6">
      {kinds.map((kind) => (
        <section key={kind} className="space-y-2">
          <h2 className="font-medium">{GROUPS[kind] ?? kind}</h2>
          <ul className="space-y-1 text-sm">
            {assumptions
              .filter((a) => a.kind === kind)
              .map((a) => (
                <li key={a.key}>
                  {a.text}
                  {a.as_of ? <span className="text-fg-secondary"> (as of {dateWords(a.as_of)})</span> : null}
                </li>
              ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
