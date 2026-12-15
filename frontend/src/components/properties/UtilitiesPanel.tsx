"use client";

import { useRouter } from "next/navigation";
import { type FormEvent, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Button } from "@/components/ui/Button";
import { Input } from "@/components/ui/Input";
import { Select } from "@/components/ui/Select";
import { f05 } from "@/lib/f05";
import type { MeterRow } from "@/lib/properties";

const UTILITIES = [
  { value: "electricity", label: "Electricity" },
  { value: "water", label: "Water" },
  { value: "gas", label: "Gas" },
  { value: "other", label: "Other" },
];
const KINDS = [
  { value: "main", label: "Main meter (the bill you pay)" },
  { value: "sub", label: "Sub meter (a tenant's)" },
];

interface BillingLine {
  [key: string]: string;
}
interface BillingRun {
  rate: string;
  rate_source: string;
  lines: BillingLine[];
}

const utilityWords = (u: string) => UTILITIES.find((x) => x.value === u)?.label ?? u;

/** Meters, readings and the tenant charge for a period, on the rules the backend already has (specs/026 US6). */
export function UtilitiesPanel({ propertyId, meters }: { propertyId: string; meters: MeterRow[] }) {
  const router = useRouter();
  const [message, setMessage] = useState<{ tone: "success" | "danger"; text: string } | null>(null);
  const [preview, setPreview] = useState<BillingRun | null>(null);
  const [busy, setBusy] = useState(false);

  async function send<T>(path: string, body: Record<string, unknown>, done: string): Promise<T | null> {
    setBusy(true);
    setMessage(null);
    const result = await f05<T>("POST", path, body, "Couldn't save that. Nothing was changed.");
    setBusy(false);
    if (!result.ok) {
      setMessage({ tone: "danger", text: result.message });
      return null;
    }
    setMessage({ tone: "success", text: done });
    return result.data;
  }

  const field = (form: FormData, name: string) => String(form.get(name) ?? "").trim();

  async function addMeter(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const made = await send(`/properties/${propertyId}/meters`, {
      kind: field(form, "kind"),
      utility: field(form, "utility"),
      identifier: field(form, "identifier") || undefined,
    }, "Meter added.");
    if (made) router.refresh();
  }

  async function addReading(event: FormEvent<HTMLFormElement>, meterId: string) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const made = await send(`/meters/${meterId}/readings`, {
      reading_date: field(form, "reading_date"),
      value: field(form, "value"),
    }, "Reading saved.");
    if (made) router.refresh();
  }

  function billingBody(form: FormData, dryRun: boolean) {
    return {
      utility: field(form, "utility"),
      period_start: field(form, "period_start"),
      period_end: field(form, "period_end"),
      flat_rate: field(form, "flat_rate") || undefined,
      main_bill_total: field(form, "main_bill_total") || undefined,
      dry_run: dryRun,
    };
  }

  async function runBilling(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const submitter = (event.nativeEvent as SubmitEvent).submitter as HTMLButtonElement | null;
    const dryRun = submitter?.value !== "run";
    const run = await send<BillingRun>(
      `/properties/${propertyId}/utility-billing`,
      billingBody(new FormData(event.currentTarget), dryRun),
      dryRun ? "This is a preview. Nothing has been charged." : "Charges worked out and kept.",
    );
    if (run) setPreview(run);
  }

  return (
    <div className="space-y-8">
      {message ? (
        <Alert tone={message.tone === "success" ? "success" : "danger"} title={message.tone === "success" ? "Done" : "Not saved"} live>
          {message.text}
        </Alert>
      ) : null}

      <section aria-labelledby="meters" className="space-y-3">
        <h2 id="meters" className="text-lg font-semibold">Meters and readings</h2>
        {meters.length === 0 ? <p className="text-fg-secondary">No meters yet.</p> : null}
        <ul className="space-y-3">
          {meters.map((meter) => (
            <li key={meter.id} className="space-y-2 rounded-card border border-line-input bg-surface p-3">
              <p className="font-medium">
                {utilityWords(meter.utility)}, {meter.kind === "main" ? "main meter" : "sub meter"}
                {meter.identifier ? ` ${meter.identifier}` : ""}
                {meter.active ? "" : " (not in use)"}
              </p>
              <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => void addReading(e, meter.id)} aria-label={`Add a reading for ${utilityWords(meter.utility)} ${meter.kind} meter`}>
                <Input label="Reading date" name="reading_date" type="date" required />
                <Input label="Reading" name="value" inputMode="decimal" required />
                <Button type="submit" variant="secondary" disabled={busy}>Save reading</Button>
              </form>
            </li>
          ))}
        </ul>
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => void addMeter(e)} aria-label="Add a meter">
          <Select label="Kind" name="kind" options={KINDS} defaultValue="sub" />
          <Select label="Utility" name="utility" options={UTILITIES} defaultValue="electricity" />
          <Input label="Meter id (optional)" name="identifier" />
          <Button type="submit" variant="secondary" disabled={busy}>Add a meter</Button>
        </form>
      </section>

      <section aria-labelledby="charges" className="space-y-3">
        <h2 id="charges" className="text-lg font-semibold">Work out tenant charges</h2>
        <p className="max-w-reading text-sm text-fg-secondary">
          Give a flat rate per unit, or the main bill total so the rate is worked out from it. Preview first: a
          preview changes nothing.
        </p>
        <form className="flex flex-wrap items-end gap-3" onSubmit={(e) => void runBilling(e)} aria-label="Work out tenant charges">
          <Select label="Utility" name="utility" options={UTILITIES} defaultValue="electricity" />
          <Input label="Period starts" name="period_start" type="date" required />
          <Input label="Period ends" name="period_end" type="date" required />
          <Input label="Flat rate per unit" name="flat_rate" inputMode="decimal" />
          <Input label="Or main bill total" name="main_bill_total" inputMode="decimal" />
          <Button type="submit" value="preview" variant="secondary" disabled={busy}>Preview</Button>
          <Button type="submit" value="run" disabled={busy}>Work out and keep</Button>
        </form>
        {preview ? (
          <div className="space-y-2" aria-live="polite">
            <p className="text-sm">
              Rate {preview.rate} per unit ({preview.rate_source === "flat" ? "the flat rate you gave" : "worked out from the main bill"}).
            </p>
            <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle">
              {preview.lines.map((line, index) => (
                <li key={index} className="flex flex-wrap gap-x-4 p-2 text-sm">
                  {Object.entries(line).map(([key, value]) => (
                    <span key={key}>
                      <span className="text-fg-secondary">{key.replace(/_/g, " ")}: </span>
                      {value}
                    </span>
                  ))}
                </li>
              ))}
            </ul>
          </div>
        ) : null}
      </section>
    </div>
  );
}
