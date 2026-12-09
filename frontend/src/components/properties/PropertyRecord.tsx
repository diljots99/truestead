import { displayDate } from "@/lib/dates";
import {
  costKindWords,
  monthlyWords,
  payerWords,
  placeWords,
  propertyTypeWords,
  type MeterRow,
  type PropertyDetails,
  type RunningCostRow,
} from "@/lib/properties";

export interface OwnerShare {
  id: string;
  name: string;
  percent: string;
}

const NOT_RECORDED = "Not recorded";

function Row({ label, value }: { label: string; value: string }) {
  return (
    <>
      <dt className="text-fg-secondary">{label}</dt>
      <dd>{value}</dd>
    </>
  );
}

/** What the owner keeps about a property: where it is, who holds it, power connections, running costs. */
export function PropertyRecord({
  details,
  owners,
  possession,
  meters,
  costs,
}: {
  details: PropertyDetails | null;
  owners: OwnerShare[];
  possession: string[];
  meters: MeterRow[];
  costs: RunningCostRow[];
}) {
  return (
    <>
      <section aria-labelledby="about-h" className="space-y-2">
        <h2 id="about-h" className="text-xl font-semibold">About this property</h2>
        {details ? (
          <dl className="grid max-w-xl grid-cols-[12rem_1fr] gap-y-1 text-sm">
            <Row label="Kind" value={propertyTypeWords(details.property_type)} />
            <Row label="Place" value={placeWords(details)} />
            <Row label="Area" value={details.area_sqft ? `${details.area_sqft} sq ft` : NOT_RECORDED} />
            <Row label="Address" value={details.address_set ? "Saved (kept private)" : NOT_RECORDED} />
            <Row label="Registry or survey reference" value={details.registry_ref_set ? "Saved (kept private)" : NOT_RECORDED} />
            <Row
              label="Property tax reference"
              value={details.property_tax_ref_last4 ? `Ends in ${details.property_tax_ref_last4}` : NOT_RECORDED}
            />
            <Row label="In possession" value={possession.length > 0 ? possession.join(", ") : NOT_RECORDED} />
          </dl>
        ) : (
          <p className="text-fg-secondary">Details are not available yet.</p>
        )}
      </section>
      <section aria-labelledby="owners-h" className="space-y-2">
        <h2 id="owners-h" className="text-xl font-semibold">Owners</h2>
        {owners.length > 0 ? (
          <ul className="space-y-1 text-sm">
            {owners.map((o) => (
              <li key={o.id}>{o.name}: {o.percent}%</li>
            ))}
          </ul>
        ) : (
          <p className="text-fg-secondary">No owners recorded.</p>
        )}
      </section>
      <section aria-labelledby="power-h" className="space-y-2">
        <h2 id="power-h" className="text-xl font-semibold">Electricity connections</h2>
        {meters.filter((m) => m.utility === "electricity").length > 0 ? (
          <ul className="space-y-3">
            {meters
              .filter((m) => m.utility === "electricity")
              .map((m) => (
                <li key={m.id} className="text-sm">
                  <p className="font-medium">
                    Account {m.identifier ?? NOT_RECORDED}
                    {m.active ? "" : " (closed)"}
                  </p>
                  <p className="text-fg-secondary">
                    {[m.provider, m.office].filter(Boolean).join(", ") || "Provider not recorded"}
                  </p>
                  <p className="text-fg-secondary">
                    Name on the bill: {m.name_on_bill ?? NOT_RECORDED} · Tariff: {m.tariff_category ?? NOT_RECORDED}
                  </p>
                  <p className="text-fg-secondary">
                    Sanctioned load: {m.sanctioned_load_kw ? `${m.sanctioned_load_kw} kW` : NOT_RECORDED} · Connected:{" "}
                    {m.connected_on ? displayDate(m.connected_on) : NOT_RECORDED}
                  </p>
                  <p className="text-fg-secondary">
                    Meter {m.meter_number ?? NOT_RECORDED} · Old account {m.previous_identifier ?? NOT_RECORDED}
                  </p>
                  {m.note ? <p>{m.note}</p> : null}
                </li>
              ))}
          </ul>
        ) : (
          <p className="text-fg-secondary">No electricity connection recorded.</p>
        )}
      </section>
      <section aria-labelledby="costs-h" className="space-y-2">
        <h2 id="costs-h" className="text-xl font-semibold">Running costs</h2>
        {costs.length > 0 ? (
          <ul className="space-y-2 text-sm">
            {costs.map((c) => (
              <li key={c.id}>
                <p className="font-medium">
                  {costKindWords(c.kind)}
                  {c.provider ? `: ${c.provider}` : ""}
                  {c.active ? "" : " (ended)"}
                </p>
                <p className="text-fg-secondary">
                  {monthlyWords(c.monthly_amount)} · {payerWords(c.payer)}
                  {c.reference ? ` · Reference ${c.reference}` : ""}
                </p>
              </li>
            ))}
          </ul>
        ) : (
          <p className="text-fg-secondary">No running costs recorded.</p>
        )}
      </section>
    </>
  );
}
