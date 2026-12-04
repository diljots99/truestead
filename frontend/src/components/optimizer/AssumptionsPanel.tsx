import { Alert } from "@/components/ui/Alert";
import type { Assumption } from "@/lib/optimizer";

/** What the figures rest on, and the plain statement that nothing here moves money. There is no
 * payment control anywhere on these screens: a prepayment is made with the lender. */
export function AssumptionsPanel({
  assumptions,
  disclaimer,
}: {
  assumptions: Assumption[];
  disclaimer: string;
}) {
  return (
    <section aria-labelledby="optimizer-assumptions" className="space-y-3">
      <h2 id="optimizer-assumptions" className="font-medium">
        What this assumes
      </h2>
      <Alert tone="info" title="Suggested, not advice">
        {disclaimer}
      </Alert>
      <ul className="list-disc space-y-1 pl-5 text-sm text-fg-secondary">
        {assumptions.map((a, i) => (
          <li key={`${a.kind}-${i}`}>{a.text}</li>
        ))}
      </ul>
    </section>
  );
}
