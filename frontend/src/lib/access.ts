/**
 * What each built-in role is meant to allow, copied from the prototype's Users and access screens.
 * Display only: roles are not stored yet, so nobody can be given one and nothing here is enforced.
 */
export type Level = "n" | "v" | "e" | "m";

export const AREAS: readonly (readonly [string, string])[] = [
  ["home", "Home and net worth"],
  ["inbox", "To review"],
  ["transactions", "Transactions"],
  ["accounts", "Accounts and debts"],
  ["bills", "Bills"],
  ["payments", "Payments"],
  ["property", "Properties, tenants and rent"],
  ["plan", "Plan and tax"],
  ["wealth", "Wealth, vehicles and cover"],
  ["records", "Records and documents"],
  ["people", "People and who owes whom"],
  ["settings", "Settings"],
  ["access", "Users and access"],
];

export const LEVEL_NAME: Record<Level, string> = { n: "No access", v: "View", e: "View and change", m: "Full control" };
export const LEVEL_MEANING: Record<Level, string> = {
  n: "Cannot open this",
  v: "Can look, cannot change anything",
  e: "Can add, edit and categorise",
  m: "Can also delete, lock months and change settings",
};

export interface RoleDef {
  id: string;
  name: string;
  who: "household" | "external";
  desc: string;
  levels: string;
  exportReports: boolean;
  fullAccountNumbers: boolean;
}

const role = (id: string, name: string, who: RoleDef["who"], desc: string, levels: string, exportReports: boolean, fullAccountNumbers: boolean): RoleDef => ({
  id, name, who, desc, levels, exportReports, fullAccountNumbers,
});

export const ROLES: readonly RoleDef[] = [
  role("owner", "Owner", "household", "Full control of everything, including who has access. There is exactly one owner; ownership can be handed over.", "m".repeat(13), true, true),
  role("admin", "Co-owner", "household", "Full control of the records. Can invite and change people, and can step in if the owner is locked out. Cannot remove or replace the owner.", "m".repeat(12) + "e", true, true),
  role("adult", "Adult member", "household", "Records money and bills like anyone in the household. Cannot change settings or access.", "v" + "e".repeat(10) + "nn", true, true),
  role("dependant", "Dependant", "household", "A child or young person. Sees only their own records and cannot change shared ones.", "vnvvnnnvnnnnn", false, false),
  role("viewer", "Family viewer", "household", "Can look at everything shared with the household but change nothing.", "v".repeat(11) + "nn", false, false),
  role("accountant", "Accountant", "external", "Reads the books and tax records, prepares the tax pack and can export. Cannot change bills or accounts.", "vvvvvvv" + "e" + "v" + "e" + "nnn", true, false),
  role("bookkeeper", "Bookkeeper", "external", "Categorises transactions and enters bills and payments. Cannot see wealth, plans or people.", "veeveennnennn", false, false),
  role("pm", "Property manager", "external", "Runs the chosen properties: rent, bills and repairs. Sees nothing about the household's money.", "nnnn" + "e" + "v" + "e" + "nn" + "v" + "nnn", false, false),
  role("adviser", "Financial adviser", "external", "Reads accounts, plans and wealth to give advice. Cannot see transactions or change anything.", "vnnvnnvvvnnnn", false, false),
  role("tenant", "Tenant", "external", "Sees only their own tenancy: rent, bills and receipts. Nothing else.", "nnnnnn" + "v" + "nnnnnn", false, false),
];

export const levelOf = (r: RoleDef, i: number): Level => (r.levels[i] as Level | undefined) ?? "n";
export const roleById = (id: string) => ROLES.find((r) => r.id === id);
