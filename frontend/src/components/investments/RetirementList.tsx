import { Money } from "@/components/Money";
import type { RetirementRow } from "@/lib/investments";

/** Retirement balances: EPF, PPF and NPS side by side. An unknown balance says Unknown. */
export function RetirementList({ accounts }: { accounts: RetirementRow[] }) {
  if (accounts.length === 0) {
    return <p className="text-fg-secondary">No retirement accounts yet.</p>;
  }
  return (
    <table className="w-full text-left">
      <caption className="sr-only">Retirement accounts</caption>
      <thead>
        <tr>
          <th scope="col">Account</th>
          <th scope="col">Balance</th>
          <th scope="col">This financial year</th>
          <th scope="col">Matures or vests</th>
        </tr>
      </thead>
      <tbody>
        {accounts.map((a) => (
          <tr key={a.holding_id}>
            <th scope="row">
              {a.display_name}
              <span className="block text-sm text-fg-secondary">
                {a.scheme.toUpperCase()}
                {a.tier ? `, tier ${a.tier}` : ""}
              </span>
            </th>
            <td>
              <Money value={a.balance === null ? null : { amount: a.balance, currency: "INR" }} />
              {a.as_of ? <span className="block text-sm text-fg-secondary">as of {a.as_of}</span> : null}
            </td>
            <td>
              <Money value={{ amount: a.contributions_this_fy, currency: "INR" }} />
            </td>
            <td>{a.maturity_or_vesting_date ?? "Not set"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
