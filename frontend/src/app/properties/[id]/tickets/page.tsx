import type { Metadata } from "next";
import { cookies } from "next/headers";

import { PropertyNew } from "@/components/properties/PropertyScreens";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";

import { Alert } from "@/components/ui/Alert";
import { serverGet } from "@/lib/bff";
import { ticketStatusWords, type TicketRow } from "@/lib/properties";

export const metadata: Metadata = { title: "Repairs" };

export default async function TicketsPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value)) return <PropertyNew id={id} tab="repairs" />;
  const page = await serverGet<{ items: TicketRow[] }>(`/properties/${id}/tickets`);
  if (!page) {
    return (
      <Alert tone="danger" title="Couldn't load the repairs">
        Try again in a moment.
      </Alert>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Repairs</h1>
      {page.items.length === 0 ? (
        <p className="text-fg-secondary">No repair tickets yet.</p>
      ) : (
        <ul className="space-y-2">
          {page.items.map((t) => (
            <li key={t.id} className="rounded-card border border-line-input bg-surface p-3">
              <p className="font-medium">{t.issue}</p>
              <p className="text-sm text-fg-secondary">
                {ticketStatusWords(t.status)} · {t.cost_bearer === "tenant" ? "Tenant pays" : "You pay"}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
