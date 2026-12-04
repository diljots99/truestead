import { Money } from "@/components/Money";

export interface TransactionRow {
  id: string;
  type: string;
  trade_date: string;
  quantity: string | null;
  net_amount: string | null;
  cash_leg_status?: string | null;
}

const WORDS: Record<string, string> = {
  purchase: "Purchase",
  sip_instalment: "SIP instalment",
  redemption: "Redemption",
  sale: "Sale",
  switch_in: "Switch in",
  switch_out: "Switch out",
  dividend_payout: "Dividend",
  dividend_reinvest: "Dividend reinvested",
};

/** A holding's transactions, newest first as the server sends them. */
export function TransactionList({ rows, currency }: { rows: TransactionRow[]; currency: string }) {
  if (rows.length === 0) return <p className="text-fg-secondary">No transactions yet.</p>;
  return (
    <table className="w-full text-left">
      <caption className="sr-only">Transactions</caption>
      <thead>
        <tr>
          <th scope="col">Date</th>
          <th scope="col">What</th>
          <th scope="col">Units</th>
          <th scope="col">Amount</th>
        </tr>
      </thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.id}>
            <th scope="row">{row.trade_date}</th>
            <td>{WORDS[row.type] ?? row.type.replace(/_/g, " ")}</td>
            <td className="tabular">{row.quantity ?? "None"}</td>
            <td>{row.net_amount === null ? "None" : <Money value={{ amount: row.net_amount, currency }} />}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
