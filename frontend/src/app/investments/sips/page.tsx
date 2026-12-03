import type { Metadata } from "next";

import { SipList } from "@/components/investments/SipList";
import { Alert } from "@/components/ui/Alert";
import type { SipRow } from "@/lib/investments";
import { investmentsGet } from "@/lib/investmentsApi";

export const metadata: Metadata = { title: "SIPs" };

export default async function Page() {
  const data = await investmentsGet<{ results: SipRow[] }>("/investments/sips");
  return (
    <main className="space-y-4 p-6">
      <h1 className="text-2xl">SIPs</h1>
      {data ? (
        <SipList sips={data.results} />
      ) : (
        <Alert tone="danger" title="Couldn't load this page">
          Try again in a moment.
        </Alert>
      )}
    </main>
  );
}
