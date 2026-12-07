import { TriangleAlert } from "lucide-react";

import { Money } from "@/components/Money";
import { type Flag, flagWords } from "@/lib/forecast";
import { dateWords } from "@/lib/networth";

/** One projected shortfall: what, when, why, and the guidance that would cover it. */
export function FlagCard({
  flag,
  accountName,
  heading = "h3",
}: {
  flag: Flag;
  accountName?: string;
  heading?: "h2" | "h3";
}) {
  const s = flag.suggestion;
  const Heading = heading;
  return (
    <article className="space-y-2 rounded-card border border-warning-border bg-warning-bg p-4 text-warning-fg">
      <Heading className="flex items-center gap-2 font-medium">
        <TriangleAlert aria-hidden="true" className="size-4" />
        {flagWords(flag.kind)}
        {accountName ? <span> · {accountName}</span> : null}
      </Heading>
      <p className="text-sm">
        From {dateWords(flag.first_breach_date)} the balance could be short by{" "}
        <Money value={flag.shortfall} />, because of {flag.cause.name} (<Money value={flag.cause.amount} />
        ).
      </p>
      {s ? (
        <p className="text-sm">
          <span className="font-medium">Guidance: </span>
          {s.text}
        </p>
      ) : null}
      <p className="text-xs">A projection, not a record. Nothing has been moved for you.</p>
    </article>
  );
}
