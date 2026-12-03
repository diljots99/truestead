"use client";

import { useState } from "react";

import { Money } from "@/components/Money";
import { FormProblem } from "@/components/obligations/Problem";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

/** Whole paise from "12000.00": integer arithmetic only, so no fraction of money is ever floated. */
function paise(amount: string): number {
  const [whole, frac = ""] = amount.split(".");
  return Number.parseInt(whole, 10) * 100 + Number.parseInt(`${frac}00`.slice(0, 2), 10);
}

/** What each bill cost out of the payment, to two places, rounding half up. */
export function eachBill(paidAmount: string, count: number): string {
  const each = Math.floor((paise(paidAmount) * 2 + count) / (count * 2));
  return `${Math.floor(each / 100)}.${String(each % 100).padStart(2, "0")}`;
}

/** One payment that covers several bills. The cost per period shown here is a preview; the server decides. */
export function AdvanceDialog({
  obligationId,
  matchId,
  firstOccurrenceId,
  paidAmount,
}: {
  obligationId: string;
  matchId: string;
  firstOccurrenceId: string;
  paidAmount: string;
}) {
  const { send, problem } = useSend();
  const [periods, setPeriods] = useState("12");
  const [offer, setOffer] = useState("");
  const [paid, setPaid] = useState("");
  const [free, setFree] = useState("");
  const count = Number(periods);
  const valid = Number.isInteger(count) && count >= 2 && count <= 60;
  const each = valid ? eachBill(paidAmount, count) : null;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    await send("POST", `/obligations/${obligationId}/advance-coverage`, {
      match_id: matchId,
      first_occurrence_id: firstOccurrenceId,
      periods_covered: count,
      ...(offer ? { offer_text: offer } : {}),
      ...(paid ? { offer_paid_periods: Number(paid) } : {}),
      ...(free ? { offer_free_periods: Number(free) } : {}),
    });
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="max-w-sm space-y-2">
      <h2 className="text-xl font-semibold">This payment covers several bills</h2>
      <FormProblem text={problem} />
      <label htmlFor="periods" className="block text-sm font-medium">
        How many bills (2 to 60)
      </label>
      <input
        id="periods"
        inputMode="numeric"
        className={FIELD}
        value={periods}
        onChange={(e) => setPeriods(e.target.value)}
      />
      <label htmlFor="offer" className="block text-sm font-medium">
        The offer, in words
      </label>
      <input id="offer" className={FIELD} value={offer} onChange={(e) => setOffer(e.target.value)} />
      <label htmlFor="offer-paid" className="block text-sm font-medium">
        Months you pay for
      </label>
      <input
        id="offer-paid"
        inputMode="numeric"
        className={FIELD}
        value={paid}
        onChange={(e) => setPaid(e.target.value)}
      />
      <label htmlFor="offer-free" className="block text-sm font-medium">
        Months free
      </label>
      <input
        id="offer-free"
        inputMode="numeric"
        className={FIELD}
        value={free}
        onChange={(e) => setFree(e.target.value)}
      />
      {each ? (
        <p className="text-fg-secondary">
          About <Money value={{ amount: each, currency: "INR" }} /> for each bill.
        </p>
      ) : null}
      <button type="submit" className={BUTTON_PRIMARY} disabled={!valid}>
        Cover these bills
      </button>
    </form>
  );
}
