import type { Metadata } from "next";
import { cookies } from "next/headers";

import { PropertyNew } from "@/components/properties/PropertyScreens";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";
import Link from "next/link";

import { Alert } from "@/components/ui/Alert";
import { serverGet } from "@/lib/bff";
import { formatMoney } from "@/lib/format/money";
import { inr, tenancyStatusWords, type TenancyRow } from "@/lib/properties";

export const metadata: Metadata = { title: "Tenancies" };

export default async function TenanciesPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value)) return <PropertyNew id={id} tab="units" />;
  const page = await serverGet<{ items: TenancyRow[] }>(`/properties/${id}/tenancies`);
  if (!page) {
    return (
      <Alert tone="danger" title="Couldn't load the tenancies">
        Try again in a moment.
      </Alert>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Tenancies</h1>
      {page.items.length === 0 ? (
        <p className="text-fg-secondary">No tenancies yet. Add one from a unit.</p>
      ) : (
        <table className="w-full text-left text-sm">
          <caption className="sr-only">Tenancies and what each tenant owes</caption>
          <thead>
            <tr className="text-fg-secondary">
              <th scope="col" className="py-1 font-medium">Unit</th>
              <th scope="col" className="py-1 font-medium">Tenant</th>
              <th scope="col" className="py-1 font-medium">Status</th>
              <th scope="col" className="py-1 text-right font-medium">Rent owed</th>
            </tr>
          </thead>
          <tbody>
            {page.items.map((t) => (
              <tr key={t.id} className="border-t border-line-input">
                <td className="py-2">
                  <Link className="text-fg-link underline" href={`/properties/${id}/tenancies/${t.id}`}>
                    {t.unit_name ?? "Unit"}
                  </Link>
                </td>
                <td className="py-2">{t.tenant.name}</td>
                <td className="py-2">{tenancyStatusWords(t.status)}</td>
                <td className="py-2 text-right tabular-nums">
                  {formatMoney(inr(t.arrears_total ?? "0")).text}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
