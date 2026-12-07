import { Money } from "@/components/Money";
import { displayDate } from "@/lib/dates";
import { type CoverageData, type CoverLine, inr } from "@/lib/insurance";

function Lines({ title, lines }: { title: string; lines: CoverLine[] }) {
  if (lines.length === 0) return null;
  return (
    <div>
      <h4 className="text-sm font-medium">{title}</h4>
      <ul className="text-sm">
        {lines.map((l) => (
          <li key={`${l.policy_id}-${l.kind}`}>
            {l.label}: <Money value={inr(l.sum_assured)} />
            {l.sum_assured_status === "Unknown" ? " (sum insured not recorded)" : ""}
          </li>
        ))}
      </ul>
    </div>
  );
}

/** Who is covered by which policy and for how much, uninsured assets, and any targets. Facts, not advice. */
export function CoverageSummary({ data }: { data: CoverageData }) {
  return (
    <div className="space-y-6">
      <section aria-labelledby="people-cover" className="space-y-3">
        <h2 id="people-cover" className="text-xl font-semibold">
          People
        </h2>
        {data.people.map((p) => (
          <div key={p.person_id} className="rounded-card border border-line-subtle bg-surface p-4">
            <h3 className="font-medium">{p.name}</h3>
            {p.no_health_cover ? <p className="text-warning-fg">{p.no_health_cover_text}</p> : null}
            <Lines title="Life" lines={p.life} />
            <Lines title="Health" lines={p.health} />
            <Lines title="Personal accident" lines={p.personal_accident} />
            <Lines title="Critical illness" lines={p.critical_illness} />
          </div>
        ))}
      </section>
      <section aria-labelledby="asset-cover" className="space-y-3">
        <h2 id="asset-cover" className="text-xl font-semibold">
          Things you own
        </h2>
        {data.assets.length === 0 ? (
          <p className="text-fg-secondary">No insured assets recorded.</p>
        ) : (
          <ul className="space-y-1 text-sm">
            {data.assets.map((a) => (
              <li key={a.label}>
                {a.label}:{" "}
                {a.insured
                  ? `insured${a.until ? ` until ${displayDate(a.until)}` : ""}`
                  : `not insured${a.uninsured_since ? ` since ${displayDate(a.uninsured_since)}` : ""}`}
              </li>
            ))}
          </ul>
        )}
      </section>
      {data.targets.length > 0 ? (
        <section aria-labelledby="targets" className="space-y-3">
          <h2 id="targets" className="text-xl font-semibold">
            Your targets
          </h2>
          <ul className="space-y-2 text-sm">
            {data.targets.map((t) => (
              <li key={t.id} className="rounded-control border border-line-subtle p-3">
                <p className="font-medium">{t.label}</p>
                <p>
                  Target <Money value={inr(t.target_amount)} />, cover <Money value={inr(t.cover)} />
                </p>
                {t.target_status === "Unknown" ? (
                  <p className="text-fg-secondary">Unknown until we have: {t.missing_inputs.join(", ")}.</p>
                ) : null}
              </li>
            ))}
          </ul>
        </section>
      ) : null}
      {data.excluded_note ? <p className="text-sm text-fg-secondary">{data.excluded_note}</p> : null}
    </div>
  );
}
