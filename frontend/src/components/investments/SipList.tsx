import { type SipRow, sipStatusWords } from "@/lib/investments";

/** SIPs with what has been paid and any months missed. Where F10 supplies no due dates, say so. */
export function SipList({ sips }: { sips: SipRow[] }) {
  if (sips.length === 0) {
    return (
      <p className="text-fg-secondary">
        No SIPs yet. They appear when four monthly purchases in a row are found.
      </p>
    );
  }
  return (
    <ul className="space-y-3">
      {sips.map((sip) => (
        <li key={sip.id} className="rounded-control border border-border p-3">
          <p className="font-medium">{sip.holding_name}</p>
          <p className="text-sm text-fg-secondary">
            ₹{sip.amount} on day {sip.day_of_month} · {sipStatusWords(sip.status)} · {sip.instalments_made}{" "}
            paid
          </p>
          {sip.months_missed.length > 0 ? (
            <p className="text-sm text-warning-fg">Missed: {sip.months_missed.join(", ")}</p>
          ) : null}
          {sip.note ? <p className="text-sm text-fg-secondary">{sip.note}</p> : null}
        </li>
      ))}
    </ul>
  );
}
