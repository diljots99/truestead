"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { api, csrfToken } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";
import { parseAmountInput } from "@/lib/format/money";

type Settings = components["schemas"]["AccountSettings"];

const PERCENT = /^\d{1,3}(\.\d{1,2})?$/;

/** The household's matching rules, in plain words. Members can read them; only the owner saves. */
export function MatchingSettingsForm({ settings, canEdit }: { settings: Settings; canEdit: boolean }) {
  const router = useRouter();
  const [days, setDays] = useState(String(settings.transfer_window_days));
  const [fee, setFee] = useState(settings.fee_tolerance_amount.amount);
  const [feePct, setFeePct] = useState(settings.fee_tolerance_pct);
  const [fxPct, setFxPct] = useState(settings.fx_tolerance_pct);
  const [problem, setProblem] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);
  const [busy, setBusy] = useState(false);

  async function save() {
    setSaved(false);
    const windowDays = Number(days);
    if (!/^\d+$/.test(days) || windowDays > 10) {
      setProblem("Enter a whole number of days from 0 to 10.");
      return;
    }
    const amount = parseAmountInput(fee);
    if (amount === null) {
      setProblem("Enter the most a bank fee can be as an amount, like 500.");
      return;
    }
    if (!PERCENT.test(feePct) || !PERCENT.test(fxPct)) {
      setProblem("Enter percentages like 1 or 2.5.");
      return;
    }
    setBusy(true);
    setProblem(null);
    const { error } = await api.PUT("/settings/accounts", {
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        transfer_window_days: windowDays,
        fee_tolerance_amount: { amount, currency: "INR" },
        fee_tolerance_pct: feePct,
        fx_tolerance_pct: fxPct,
      },
    });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't save the settings. Check your connection and try again."));
      return;
    }
    setSaved(true);
    router.refresh();
  }

  const fields = [
    {
      id: "window",
      label: "Days apart",
      value: days,
      set: setDays,
      help: "Two entries can be the same transfer if they are dated this many days apart or fewer. 0 to 10.",
    },
    {
      id: "fee",
      label: "Largest bank fee (₹)",
      value: fee,
      set: setFee,
      help: "If less arrived than left, the difference can be a fee up to this amount, or the percentage below if that is lower.",
    },
    {
      id: "fee-pct",
      label: "Largest bank fee (%)",
      value: feePct,
      set: setFeePct,
      help: "As a share of the amount that left.",
    },
    {
      id: "fx-pct",
      label: "Exchange-rate leeway (%)",
      value: fxPct,
      set: setFxPct,
      help: "How far a currency exchange can be from the day's published rate and still be suggested.",
    },
  ];

  return (
    <form
      noValidate
      className="max-w-reading space-y-4"
      onSubmit={(event) => {
        event.preventDefault();
        void save();
      }}
    >
      {problem ? (
        <Alert tone="danger" title="Not saved" live>
          {problem}
        </Alert>
      ) : null}
      {saved ? <Alert tone="success" title="Saved" /> : null}
      {fields.map((f) => (
        <div key={f.id} className="space-y-1">
          <label htmlFor={f.id} className="block text-sm font-medium">
            {f.label}
          </label>
          <input
            id={f.id}
            value={f.value}
            inputMode="decimal"
            disabled={!canEdit}
            onChange={(e) => f.set(e.target.value)}
            aria-describedby={`${f.id}-help`}
            className={`${FIELD} tabular max-w-40`}
          />
          <p id={`${f.id}-help`} className="text-sm text-fg-secondary">
            {f.help}
          </p>
        </div>
      ))}
      {canEdit ? (
        <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
          {busy ? "Saving…" : "Save settings"}
        </button>
      ) : (
        <p className="text-sm text-fg-muted">Only the household owner can change these.</p>
      )}
    </form>
  );
}
