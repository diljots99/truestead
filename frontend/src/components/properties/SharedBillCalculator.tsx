"use client";

import Decimal from "decimal.js";
import Link from "next/link";
import { useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Input } from "@/components/ui/Input";
import { ProtoCard, ProtoTable } from "@/components/ui/Page";
import { Select } from "@/components/ui/Select";
import { inr } from "@/lib/properties";

export interface CalcFloor {
  meterId: string;
  unit: string;
  tenant: string | null;
}
export interface CalcProperty {
  id: string;
  name: string;
  floors: CalcFloor[];
}

const money = (a: Decimal.Value) => <Money value={inr(new Decimal(a).toFixed(2))} />;
const num = (s: string) => {
  const t = s.trim().replace(/,/g, "");
  return /^\d+(\.\d+)?$/.test(t) ? new Decimal(t) : null;
};

/** Split an amount into n parts that add up to it exactly, the odd paise going to the first parts. */
export function splitEven(total: Decimal, n: number): Decimal[] {
  if (n === 0) return [];
  const cents = total.times(100).toDecimalPlaces(0, Decimal.ROUND_HALF_UP);
  const base = cents.div(n).floor();
  let extra = cents.minus(base.times(n)).toNumber();
  return Array.from({ length: n }, () => {
    const c = base.plus(extra > 0 ? 1 : 0);
    extra -= 1;
    return c.div(100);
  });
}

/**
 * The prototype's "Share a main electricity bill": the main bill less owner-only charges, divided by the
 * main meter's units, gives a rate. Each floor pays its own use plus an equal share of the units that no
 * sub-meter covers. A preview only: it keeps nothing.
 */
export function SharedBillCalculator({ properties }: { properties: CalcProperty[] }) {
  const [pid, setPid] = useState(properties[0]?.id ?? "");
  const [total, setTotal] = useState("");
  const [fixed, setFixed] = useState("0");
  const [mainUnits, setMainUnits] = useState("");
  const [used, setUsed] = useState<Record<string, string>>({});
  const property = properties.find((p) => p.id === pid) ?? properties[0];

  if (!property) {
    return (
      <ProtoCard title="Share a main electricity bill">
        <p>Add a property with sub-meters on its Utilities page to share a main bill between floors.</p>
      </ProtoCard>
    );
  }

  const T = num(total);
  const F = num(fixed);
  const MU = num(mainUnits);
  const floors = property.floors;
  const ready = T !== null && F !== null && MU !== null;
  const problem = !ready
    ? ""
    : MU.lte(0)
      ? "The main meter shows no units, so no rate can be worked out."
      : F.gt(T)
        ? "Owner-only charges must be between zero and the bill total."
        : "";
  let body = null;
  if (ready && !problem) {
    const rate = T.minus(F).div(MU).toDecimalPlaces(4, Decimal.ROUND_HALF_UP);
    const units = floors.map((f) => num(used[f.meterId] ?? "") ?? new Decimal(0));
    const common = Decimal.max(0, MU.minus(units.reduce((a, b) => a.plus(b), new Decimal(0)))).times(rate);
    const lets = floors.map((f, i) => i).filter((i) => floors[i].tenant);
    const shares = splitEven(common, lets.length);
    const rows = floors.map((f, i) => {
      const own = units[i].times(rate).toDecimalPlaces(2, Decimal.ROUND_HALF_UP);
      const share = floors[i].tenant ? shares[lets.indexOf(i)] : new Decimal(0);
      return [
        f.unit,
        f.tenant ?? "Vacant: owner pays",
        units[i].toString(),
        money(own),
        money(share),
        <b key="t">{money(own.plus(share))}</b>,
      ];
    });
    body = (
      <>
        <p>
          Rate = ({new Decimal(T).toFixed(2)} − {new Decimal(F).toFixed(2)}) ÷ {MU.toString()} units = <b>₹{rate.toFixed(4)} a unit</b>. Units not on a sub-meter are shared equally between let floors.
        </p>
        <ProtoTable
          caption="Preview of what each floor pays"
          columns={[{ h: "Unit" }, { h: "Tenant" }, { h: "Units", num: true }, { h: "Own use", num: true }, { h: "Common share", num: true }, { h: "Total", num: true }]}
          rows={rows}
          empty="This property has no sub-meters."
        />
      </>
    );
  }

  return (
    <ProtoCard title={`Share a main electricity bill: ${property.name}`}>
      <div className="flex flex-wrap items-end gap-3">
        {properties.length > 1 ? (
          <Select label="Property" value={pid} onChange={(e) => setPid(e.target.value)} options={properties.map((p) => ({ value: p.id, label: p.name }))} />
        ) : null}
        <Input label="Main bill total (₹)" inputMode="decimal" value={total} onChange={(e) => setTotal(e.target.value)} />
        <Input label="Charges only the owner pays (₹)" inputMode="decimal" value={fixed} onChange={(e) => setFixed(e.target.value)} />
        <Input label="Units on the main meter" inputMode="decimal" value={mainUnits} onChange={(e) => setMainUnits(e.target.value)} />
      </div>
      {floors.length > 0 ? (
        <fieldset className="space-y-2">
          <legend className="text-sm font-medium">Units each sub-meter used</legend>
          <div className="flex flex-wrap gap-3">
            {floors.map((f) => (
              <Input
                key={f.meterId}
                label={`${f.unit}: units used`}
                inputMode="decimal"
                value={used[f.meterId] ?? ""}
                onChange={(e) => setUsed({ ...used, [f.meterId]: e.target.value })}
              />
            ))}
          </div>
        </fieldset>
      ) : null}
      {problem ? <Alert tone="danger" title={problem} live /> : null}
      {!ready ? <p className="text-sm text-fg-secondary">Fill in the bill total, the owner-only charges and the main meter&apos;s units to see the split.</p> : null}
      {body}
      <p className="text-sm text-fg-secondary">
        This is a preview and keeps nothing. To work the charges out from saved readings and keep them, use{" "}
        <Link className="text-fg-link underline" href={`/properties/${property.id}/utilities`}>Work out tenant charges</Link> on the property&apos;s Utilities page.
      </p>
    </ProtoCard>
  );
}
