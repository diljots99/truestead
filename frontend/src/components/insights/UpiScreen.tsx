"use client";

import { useEffect, useState } from "react";

import { UPI_VIEWS, type UpiRow, type UpiSummary } from "@/components/insights/UpiBreakdown";
import { Money } from "@/components/Money";
import { ProtoTable, StatGrid } from "@/components/ui/Page";
import { Tabs } from "@/components/ui/Tabs";
import { f05, inr } from "@/lib/f05";

interface Range {
  from: string;
  to: string;
}

function Rows({ by, initial, from, to }: Range & { by: string; initial: UpiRow[] | null }) {
  const [list, setList] = useState<UpiRow[] | null>(initial);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (initial !== null) return;
    let live = true;
    void f05<{ results: UpiRow[] }>("GET", `/upi/breakdown?by=${by}&from=${from}&to=${to}`).then((result) => {
      if (!live) return;
      if (result.ok) setList(result.data.results);
      else setError(result.message);
    });
    return () => {
      live = false;
    };
  }, [by, from, to, initial]);

  if (error) {
    return (
      <p role="alert" className="text-sm text-danger-fg">
        {error}
      </p>
    );
  }
  if (!list) return <p className="text-fg-secondary">Loading…</p>;
  return (
    <ProtoTable
      caption="UPI spending this month"
      columns={[{ h: "Name" }, { h: "Payments", num: true }, { h: "Paid out", num: true }, { h: "Received", num: true }]}
      rows={list.map((r) => [
        r.label || "Not categorised",
        r.count,
        <Money key="o" value={inr(r.outflow)} />,
        <Money key="i" value={inr(r.inflow)} />,
      ])}
      empty="No UPI payments in this period."
    />
  );
}

/** The prototype's UPI screen: paid out and received, then one table grouped four ways. */
export function UpiScreen({ summary, initial, from, to }: Range & { summary: UpiSummary; initial: UpiRow[] }) {
  return (
    <div className="space-y-4">
      <StatGrid
        items={[
          { title: "Paid out", value: <Money value={inr(summary.outflow)} /> },
          { title: "Received", value: <Money value={inr(summary.inflow)} /> },
        ]}
      />
      <Tabs
        label="Group UPI spending"
        tabs={UPI_VIEWS}
        render={(id) => <Rows key={id} by={id} initial={id === "payee" ? initial : null} from={from} to={to} />}
      />
    </div>
  );
}
