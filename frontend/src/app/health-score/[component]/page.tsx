import type { Metadata } from "next";
import Link from "next/link";
import { Suspense } from "react";

import { ComponentScreen } from "@/components/home/ComponentScreen";
import { GapLine } from "@/components/health/GapLine";
import { BandCurve } from "@/components/health/BandCurve";
import { Alert } from "@/components/ui/Alert";
import { Skeleton } from "@/components/ui/Skeleton";
import { serverGet } from "@/lib/bff";
import { type ComponentDetail, dateWords, metricWords, unknownWords } from "@/lib/health";
import { newDesignOn } from "@/lib/nav/uxFlagServer";

export const metadata: Metadata = { title: "How this part is worked out" };

async function View({ params }: { params: Promise<{ component: string }> }) {
  const { component } = await params;
  const d = await serverGet<ComponentDetail>(`/health-score/components/${encodeURIComponent(component)}`);
  if (await newDesignOn()) return <ComponentScreen detail={d} />;
  if (!d) {
    return (
      <Alert tone="danger" title="Couldn't load this part of the score">
        Try again in a moment.
      </Alert>
    );
  }
  const r = d.result;
  return (
    <div className="space-y-6">
      <h1 className="font-serif text-3xl font-semibold">{r.title}</h1>
      <p>
        {r.status === "known"
          ? metricWords(r.metric, r.metric_unit)
          : unknownWords(r.unknown_reason, r.unknown_message)}
      </p>
      <GapLine gap={r.gap} />
      <BandCurve bands={d.bands} metric={r.metric} unit={r.metric_unit} />
      <table className="w-full text-left text-sm">
        <caption className="py-1 text-left font-medium">What went into it</caption>
        <thead>
          <tr>
            <th scope="col">Figure</th>
            <th scope="col">Value</th>
            <th scope="col">As of</th>
            <th scope="col">Source</th>
          </tr>
        </thead>
        <tbody>
          {d.inputs.map((i) => (
            <tr key={i.key}>
              <th scope="row" className="font-normal">
                {i.label}
              </th>
              <td>{i.value === null ? "Unknown" : metricWords(i.value, i.unit)}</td>
              <td>{i.as_of ? dateWords(i.as_of) : "Not dated"}</td>
              <td>
                {i.drill_down ? (
                  <Link className="text-fg-link underline" href={i.drill_down}>
                    Open {i.source_module}
                  </Link>
                ) : (
                  i.source_module
                )}
                {i.held_by_other ? " (held by someone else)" : ""}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      <Link className="text-fg-link underline" href="/health-score">
        Back to the score
      </Link>
    </div>
  );
}

export default function ComponentPage({ params }: { params: Promise<{ component: string }> }) {
  return (
    <Suspense fallback={<Skeleton label="Loading this part" rows={4} />}>
      <View params={params} />
    </Suspense>
  );
}
