import type { Metadata } from "next";

import { cookies } from "next/headers";

import { StaffScreen } from "@/components/properties/StaffScreen";
import { Alert } from "@/components/ui/Alert";
import { isUxFlagOn, UX_FLAG_COOKIE } from "@/lib/nav/uxFlag";
import { serverGet } from "@/lib/bff";

export const metadata: Metadata = { title: "Vendors" };

interface Person {
  id: string;
  name: string;
  role?: string;
  services?: string[];
  id_number?: string | null;
  contact?: string | null;
}

export default async function VendorsPage() {
  if (isUxFlagOn((await cookies()).get(UX_FLAG_COOKIE)?.value)) return <StaffScreen />;
  const page = await serverGet<{ items: Person[] }>("/vendors");
  if (!page) {
    return (
      <Alert tone="danger" title="Couldn't load this list">
        Try again in a moment.
      </Alert>
    );
  }
  return (
    <div className="space-y-4">
      <h1 className="font-serif text-3xl font-semibold">Vendors</h1>
      {page.items.length === 0 ? (
        <p className="text-fg-secondary">Nobody added yet.</p>
      ) : (
        <ul className="space-y-2">
          {page.items.map((p) => (
            <li key={p.id} className="rounded-card border border-line-input bg-surface p-3">
              <p className="font-medium">{p.name}</p>
              <p className="text-sm text-fg-secondary">
                {p.role ?? p.services?.join(", ") ?? ""}
                {p.id_number ?? p.contact ? ` · ${p.id_number ?? p.contact}` : ""}
              </p>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
