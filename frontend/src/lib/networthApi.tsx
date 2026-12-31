import "server-only";

import { DashboardControls, type PersonOption } from "@/components/networth/DashboardControls";
import { serverGet } from "@/lib/bff";
import { dashboardQuery } from "@/lib/networth";

export type SearchParams = Promise<Record<string, string | string[] | undefined>>;

export interface Chosen {
  scope: string;
  basis: string;
  as_of: string;
}

function one(value: string | string[] | undefined): string {
  return (Array.isArray(value) ? value[0] : value) ?? "";
}

/** What the person picked in the controls, read from the address. */
export async function chosenFrom(searchParams: SearchParams): Promise<Chosen> {
  const q = await searchParams;
  return { scope: one(q.scope) || "household", basis: one(q.basis) || "legal", as_of: one(q.as_of) };
}

/** GET a dashboard endpoint with what the person picked. Null when it fails. */
export function dashboardGet<T>(path: string, chosen: Chosen, extra = ""): Promise<T | null> {
  const query = dashboardQuery(chosen);
  const joined = extra ? `${query}${query ? "&" : "?"}${extra}` : query;
  return serverGet<T>(`/dashboard${path}${joined}`);
}

interface PeoplePage {
  results?: { id: string; display_name: string; in_household: boolean; active: boolean }[];
}

/** The controls bar, with the household's people to choose from. */
export async function Controls({
  path,
  chosen,
  keep,
  note,
}: {
  path: string;
  chosen: Chosen;
  keep?: Record<string, string>;
  note?: { today: string };
}) {
  const page = await serverGet<PeoplePage>("/people");
  const people: PersonOption[] = (page?.results ?? [])
    .filter((p) => p.in_household && p.active)
    .map((p) => ({ id: p.id, name: p.display_name }));
  return (
    <DashboardControls
      path={path}
      scope={chosen.scope}
      basis={chosen.basis}
      asOf={chosen.as_of}
      people={people}
      canChooseScope={people.length > 0}
      keep={keep}
      note={note}
    />
  );
}
