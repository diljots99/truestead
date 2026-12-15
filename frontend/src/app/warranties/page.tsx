import type { Metadata } from "next";
import Link from "next/link";

import { CoverageText } from "@/components/assets/CoverageText";
import { Alert } from "@/components/ui/Alert";
import type { CoverageView } from "@/lib/assets";
import { assetsGet } from "@/lib/assetsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { WarrantiesScreen } from "@/components/wealth/AssetsScreens";

export const metadata: Metadata = { title: "Warranties" };

interface Row extends CoverageView {
  asset_id: string;
  name: string;
}

export default async function WarrantiesPage() {
  const view = await assetsGet<{ items: Row[]; due_soon: Row[]; expiring_window_days: number }>(
    "/warranty-coverage",
  );
  if (!view) {
    return (
      <Alert tone="danger" title="Couldn't load your warranties">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <WarrantiesScreen items={view.items} dueSoon={view.due_soon} windowDays={view.expiring_window_days} />;
  return (
    <div className="space-y-6">
      <h1 className="text-2xl font-semibold">Warranties</h1>
      <section aria-labelledby="due-soon" className="space-y-2">
        <h2 id="due-soon" className="text-lg font-medium">
          Ending in the next {view.expiring_window_days} days
        </h2>
        {view.due_soon.length === 0 ? (
          <p className="text-fg-secondary">Nothing is ending soon.</p>
        ) : (
          <ul className="space-y-2">
            {view.due_soon.map((row) => (
              <li key={row.asset_id}>
                <Link href={`/assets/${row.asset_id}`} className="underline">
                  {row.name}
                </Link>{" "}
                <CoverageText coverage={row} />
              </li>
            ))}
          </ul>
        )}
      </section>
      <table className="w-full text-left">
        <caption className="sr-only">Cover for every asset</caption>
        <thead>
          <tr>
            <th scope="col">Asset</th>
            <th scope="col">Cover</th>
          </tr>
        </thead>
        <tbody>
          {view.items.map((row) => (
            <tr key={row.asset_id}>
              <th scope="row" className="font-normal">
                <Link href={`/assets/${row.asset_id}`} className="underline">
                  {row.name}
                </Link>
              </th>
              <td>
                <CoverageText coverage={row} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
