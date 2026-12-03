import { Money } from "@/components/Money";
import { type GuidanceViewData, PROGRESS_WORDS } from "@/lib/loans";

/** What you agreed with a person, and a suggestion (never an obligation) to meet it. */
export function CommitmentPanel({ guidance }: { guidance: GuidanceViewData }) {
  return (
    <section aria-label="Commitment" className="space-y-1">
      <p>{PROGRESS_WORDS[guidance.progress]}</p>
      {guidance.suggested_instalment ? (
        <p>
          {guidance.label}: about <Money value={guidance.suggested_instalment} /> a month would clear it by
          the date.
        </p>
      ) : null}
    </section>
  );
}
