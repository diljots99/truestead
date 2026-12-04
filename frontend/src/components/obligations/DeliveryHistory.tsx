import { displayDate } from "@/lib/dates";
import { ALERT_TYPE_WORDS, CHANNEL_WORDS, DELIVERY_WORDS, type DeliveryRow } from "@/lib/obligations";

/** What was sent, where and whether it arrived. Never shows an address. */
export function DeliveryHistory({ rows }: { rows: DeliveryRow[] }) {
  if (rows.length === 0) return <p className="text-fg-secondary">Nothing has been sent yet.</p>;
  return (
    <table className="w-full max-w-reading text-sm">
      <caption className="sr-only">Reminders sent, newest first</caption>
      <thead>
        <tr className="text-left text-fg-secondary">
          <th scope="col">When</th>
          <th scope="col">What</th>
          <th scope="col">Where</th>
          <th scope="col">Result</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((r, i) => (
          <tr key={`${r.alert_id}-${r.channel}-${i}`}>
            <td>{displayDate(r.at.slice(0, 10))}</td>
            <td>{ALERT_TYPE_WORDS[r.alert_type] ?? "Alert"}</td>
            <td>{CHANNEL_WORDS[r.channel] ?? r.channel}</td>
            <td>
              {DELIVERY_WORDS[r.status] ?? "Unknown"}
              {r.attempts > 1 ? `, after ${r.attempts} tries` : ""}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
