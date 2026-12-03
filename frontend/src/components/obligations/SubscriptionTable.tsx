import { Money } from "@/components/Money";
import { displayDate } from "@/lib/dates";
import type { SubscriptionItem } from "@/lib/obligations";

const STATUS: Record<string, string> = {
  trial: "On trial",
  active: "Active",
  paused: "Paused",
  cancelled: "Cancelled",
};

/** Subscriptions with the yearly cost, which is worked out, never typed in. */
export function SubscriptionTable({ items }: { items: SubscriptionItem[] }) {
  if (items.length === 0) return <p className="text-fg-secondary">No subscriptions yet.</p>;
  return (
    <table className="w-full max-w-reading text-sm">
      <caption className="sr-only">Subscriptions with price and next renewal</caption>
      <thead>
        <tr className="text-left text-fg-secondary">
          <th scope="col">Service</th>
          <th scope="col">Status</th>
          <th scope="col" className="text-right">
            Price
          </th>
          <th scope="col" className="text-right">
            Per year
          </th>
          <th scope="col">Next renewal</th>
        </tr>
      </thead>
      <tbody>
        {items.map((s) => (
          <tr key={s.id}>
            <th scope="row" className="text-left font-normal">
              {s.provider}
              {s.plan ? <span className="block text-xs text-fg-secondary">{s.plan}</span> : null}
              {s.open_alerts.length > 0 ? (
                <span className="block text-xs text-warning-fg">
                  {s.open_alerts[0].detail || "Needs a look"}
                </span>
              ) : null}
            </th>
            <td>{STATUS[s.status] ?? "Unknown"}</td>
            <td className="text-right">
              <Money value={s.price} />
            </td>
            <td className="text-right">
              <Money value={s.annualised_cost} />
            </td>
            <td>{s.next_renewal ? displayDate(s.next_renewal) : "None planned"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
