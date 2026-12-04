import { type Explanation, dateWords } from "@/lib/health";

/** Why the score moved between two month-ends: the parts add up to the change. */
export function ChangeExplanation({ explanation: e }: { explanation: Explanation }) {
  return (
    <section
      aria-label="Why it changed"
      className="space-y-2 rounded-card border border-line-subtle bg-surface p-4"
    >
      <h2 className="font-medium">
        Why the score changed, {dateWords(e.previous_month_end)} to {dateWords(e.month_end)}
      </h2>
      {e.change === null ? (
        <p className="text-sm text-fg-secondary">{e.note}</p>
      ) : (
        <>
          <ul className="space-y-1 text-sm">
            {e.parts.map((p) => (
              <li key={p.component_key} className="flex justify-between gap-2">
                <span>{p.reason}</span>
                <span className="tabular">
                  {p.delta > 0 ? `+${p.delta}` : p.delta < 0 ? `−${Math.abs(p.delta)}` : "0"}
                </span>
              </li>
            ))}
            <li className="flex justify-between gap-2 border-t border-line-subtle pt-1 font-medium">
              <span>Total change</span>
              <span className="tabular">
                {e.change > 0 ? `+${e.change}` : e.change < 0 ? `−${Math.abs(e.change)}` : "0"}
              </span>
            </li>
          </ul>
          {e.settings_changed ? (
            <p className="text-sm text-fg-secondary">Your weights or bands changed between these months.</p>
          ) : null}
        </>
      )}
    </section>
  );
}
