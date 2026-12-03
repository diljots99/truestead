import "server-only";

import { Alert } from "@/components/ui/Alert";
import { serverGet } from "@/lib/bff";
import { type CategoryChoice, categoryChoices } from "@/lib/f05";

/** The categories a person can pick, for page-level forms. Null when they could not be loaded. */
export async function loadChoices(): Promise<CategoryChoice[] | null> {
  const rows =
    await serverGet<{ id?: string; name?: string; active?: boolean; is_uncategorised?: boolean }[]>(
      "/categories",
    );
  return rows ? categoryChoices(rows) : null;
}

export function LoadFailed({ what }: { what: string }) {
  return (
    <Alert tone="danger" title={`Couldn't load ${what}`}>
      Sign in again, or retry in a moment.
    </Alert>
  );
}
