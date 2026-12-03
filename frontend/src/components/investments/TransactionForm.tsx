"use client";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { parseAmountInput } from "@/lib/format/money";

import { useAction } from "./useAction";

export const TXN_TYPES: [string, string][] = [
  ["purchase", "Purchase"],
  ["sip_instalment", "SIP instalment"],
  ["redemption", "Redemption or sale"],
  ["dividend_payout", "Dividend paid out"],
  ["dividend_reinvest", "Dividend reinvested"],
  ["bonus", "Bonus units"],
  ["split", "Split"],
];

/** Record a transaction yourself. Quantity and price, or a gross amount, depending on the type. */
export function TransactionForm({ holdingId }: { holdingId: string }) {
  const { run, problem, setProblem, busy } = useAction();

  async function submit(form: HTMLFormElement) {
    const value = (name: string) => (form.elements.namedItem(name) as HTMLInputElement).value.trim();
    if (!value("trade_date")) {
      setProblem("Enter the date of the transaction.");
      return;
    }
    const price = value("price") ? parseAmountInput(value("price")) : undefined;
    const gross = value("gross") ? parseAmountInput(value("gross")) : undefined;
    if (price === null || gross === null) {
      setProblem("Enter amounts like 1250.50.");
      return;
    }
    const done = await run("POST", "/transactions", {
      holding_id: holdingId,
      type: value("type"),
      trade_date: value("trade_date"),
      quantity: value("quantity") || undefined,
      price,
      gross_amount: gross,
    });
    if (done) form.reset();
  }

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
      className="max-w-reading space-y-3"
      noValidate
    >
      <h2 className="text-lg font-semibold">Record a transaction</h2>
      {problem ? (
        <Alert tone="danger" title="This transaction wasn't saved" live>
          {problem}
        </Alert>
      ) : null}
      <div className="grid gap-3 sm:grid-cols-2">
        <label className="space-y-1 text-sm">
          <span>Type</span>
          <select name="type" className={FIELD} defaultValue="purchase">
            {TXN_TYPES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1 text-sm">
          <span>Date</span>
          <input name="trade_date" type="date" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Units</span>
          <input name="quantity" inputMode="decimal" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Price per unit (₹)</span>
          <input name="price" inputMode="decimal" className={FIELD} />
        </label>
        <label className="space-y-1 text-sm">
          <span>Amount (₹), when there are no units</span>
          <input name="gross" inputMode="decimal" className={FIELD} />
        </label>
      </div>
      <button type="submit" disabled={busy} className={BUTTON_PRIMARY}>
        {busy ? "Saving the transaction" : "Save the transaction"}
      </button>
    </form>
  );
}
