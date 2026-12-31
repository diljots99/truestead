import Link from "next/link";
import type { ReactNode } from "react";

import { Badge } from "@/components/ui/Display";
import { EmptyState } from "@/components/ui/EmptyState";
import { KeyValue, LinkButton, NotAvailableYet, PageHeader, ProtoCard, ProtoTable, StatGrid } from "@/components/ui/Page";
import { AREAS, LEVEL_MEANING, type Level, levelOf, ROLES, type RoleDef, roleById } from "@/lib/access";

export interface AccessPerson {
  id: string;
  display_name: string;
  relationship?: string | null;
  in_household: boolean;
  is_platform_user?: boolean;
  active: boolean;
}

export const NOT_STORED_ROLES =
  "Roles are not stored yet. This shows what each built-in role is meant to allow. Nobody can be given a role, and nothing here is enforced.";

export function AccessTabs({ current }: { current: "access" | "roles" | "log" }) {
  const items = [
    ["access", "People with access", "/settings/access"],
    ["roles", "Roles", "/settings/roles"],
    ["log", "Access log", "/settings/access-log"],
  ] as const;
  return (
    <nav aria-label="Access sections" className="flex flex-wrap gap-4 text-sm">
      {items.map(([id, label, href]) => (
        <Link key={id} href={href} aria-current={current === id ? "page" : undefined} className="underline aria-[current=page]:font-semibold aria-[current=page]:no-underline">
          {label}
        </Link>
      ))}
    </nav>
  );
}

/** A role's level in one area, in words and never colour alone. */
export function LevelChip({ level }: { level: Level }) {
  if (level === "n")
    return (
      <>
        <span aria-hidden="true" className="text-fg-muted">–</span>
        <span className="sr-only">No access</span>
      </>
    );
  if (level === "v") return <>View</>;
  return <Badge tone={level === "e" ? "success" : "warning"}>{level === "e" ? "Change" : "Full"}</Badge>;
}

/** The role a person is shown with. Only the owner is known; every other member is shown as a member. */
const roleLabel = (p: AccessPerson) => (p.relationship === "self" ? "Owner" : p.in_household ? "Member" : "Outside the household");

/** People with access: everyone who signs in to this household, from the people list. */
export function AccessPage({ people }: { people: AccessPerson[] | null }) {
  if (!people) {
    return (
      <div className="space-y-4">
        <PageHeader title="Users and access" />
        <EmptyState title="Couldn't load people" body="Try again in a moment." />
      </div>
    );
  }
  const users = people.filter((p) => p.is_platform_user);
  const active = users.filter((p) => p.active);
  const inside = users.filter((p) => p.in_household);
  const outside = users.filter((p) => !p.in_household);
  const row = (p: AccessPerson) => [
    <Link key="n" href={`/settings/user/${p.id}`} className="text-fg-link underline">
      {p.display_name}
    </Link>,
    roleLabel(p),
    p.active ? <Badge key="s" tone="success">Active</Badge> : <Badge key="s">Inactive</Badge>,
    <LinkButton key="a" href={`/settings/user/${p.id}`}>
      Open<span className="sr-only"> {p.display_name}</span>
    </LinkButton>,
  ];
  const cols = [{ h: "Person" }, { h: "Role" }, { h: "Status" }, { h: "Action" }];
  return (
    <div className="space-y-4">
      <PageHeader title="Users and access" actions={<LinkButton href="/people#add-member" primary>Add a household member</LinkButton>} />
      <AccessTabs current="access" />
      <p className="max-w-reading text-fg-secondary">
        Everyone who can open this household&apos;s records. A person is either a member of the household or someone outside it, such as an accountant, a property manager or a tenant.
      </p>
      <StatGrid
        items={[
          { title: "People with access", value: String(active.length), note: `${inside.filter((p) => p.active).length} in the household, ${outside.filter((p) => p.active).length} outside it` },
          { title: "Waiting to accept", value: "Unknown", note: "Invitations are not stored yet" },
          { title: "Outside the household", value: String(outside.filter((p) => p.active).length), note: "Outside people are not stored yet" },
          { title: "Need a look", value: active.length < 2 ? "1" : "0", note: active.length < 2 ? "See the list below" : "Nothing to review" },
        ]}
      />
      <NotAvailableYet>
        Inviting people, roles, access end dates, the second sign-in step and last sign-in are not stored yet. This list shows who has a sign-in today.
      </NotAvailableYet>
      <ProtoCard title="Needs a look">
        {active.length < 2 ? (
          <p>
            <Badge tone="warning">Check</Badge> Only the owner can manage access. If the owner is locked out, nobody can fix it. Make another adult a Co-owner once roles are available.
          </p>
        ) : (
          <p>
            <Badge tone="success">All good</Badge> Nobody has access they should not have.
          </p>
        )}
      </ProtoCard>
      <ProtoCard title="Household members">
        <ProtoTable caption="People in the household" columns={cols} rows={inside.map(row)} empty="Nobody in the household has a sign-in yet." />
      </ProtoCard>
      <ProtoCard title="People outside the household">
        <ProtoTable caption="Outside people with access" columns={cols} rows={outside.map(row)} empty="Nobody outside the household has access." />
      </ProtoCard>
    </div>
  );
}

function RolesMatrix() {
  return (
    <div className="overflow-x-auto rounded-card border border-line-subtle bg-surface" tabIndex={0} role="region" aria-label="Permissions by role. Scroll sideways to see every role.">
      <table className="w-full border-collapse text-sm">
        <caption className="sr-only">What each role can do in each part of Truestead</caption>
        <thead className="bg-surface-sunken">
          <tr>
            <th scope="col" className="px-3 py-2 text-left font-semibold">Part of Truestead</th>
            {ROLES.map((r) => (
              <th key={r.id} scope="col" className="px-3 py-2 text-left font-semibold">
                <Link href={`/settings/role/${r.id}`} className="text-fg-link underline">{r.name}</Link>
                <span className="block text-xs font-normal text-fg-secondary">{r.who === "household" ? "Household" : "Outside"}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {AREAS.map(([k, n], i) => (
            <tr key={k} className="border-t border-line-subtle">
              <th scope="row" className="px-3 py-2 text-left font-normal">{n}</th>
              {ROLES.map((r) => (
                <td key={r.id} className="px-3 py-2">
                  <LevelChip level={levelOf(r, i)} />
                </td>
              ))}
            </tr>
          ))}
          {(
            [
              ["Export and share reports", "exportReports"],
              ["See full account numbers", "fullAccountNumbers"],
            ] as const
          ).map(([label, key]) => (
            <tr key={key} className="border-t border-line-subtle">
              <th scope="row" className="px-3 py-2 text-left font-normal">{label}</th>
              {ROLES.map((r) => (
                <td key={r.id} className="px-3 py-2">{r[key] ? "Yes" : <span className="text-fg-muted">No</span>}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function RolesPage() {
  return (
    <div className="space-y-4">
      <PageHeader title="Roles" />
      <AccessTabs current="roles" />
      <p className="max-w-reading text-fg-secondary">
        A role is a named set of permissions. Give each person one role instead of setting things one by one. Built-in roles cannot be changed.
      </p>
      <NotAvailableYet>{NOT_STORED_ROLES}</NotAvailableYet>
      <ProtoCard title="Roles">
        <ProtoTable
          caption="Roles and who has them"
          columns={[{ h: "Role" }, { h: "For" }, { h: "What it is for" }, { h: "Action" }]}
          rows={ROLES.map((r) => [
            <Link key="n" href={`/settings/role/${r.id}`} className="text-fg-link underline">{r.name}</Link>,
            r.who === "household" ? "Household members" : "Outside people",
            r.desc,
            <LinkButton key="a" href={`/settings/role/${r.id}`}>
              Open<span className="sr-only"> {r.name}</span>
            </LinkButton>,
          ])}
        />
      </ProtoCard>
      <ProtoCard title="Who can do what">
        <p className="text-fg-secondary">
          One column per role. <b>View</b> is read-only. <b>Change</b> can add, edit and categorise. <b>Full</b> can also delete, lock months and change settings of that part.
        </p>
        <RolesMatrix />
      </ProtoCard>
    </div>
  );
}

function PermissionRows({ role }: { role: RoleDef }) {
  return (
    <ProtoTable
      caption={`What ${role.name} can do in each part of Truestead`}
      columns={[{ h: "Part of Truestead" }, { h: "Level" }, { h: "Meaning" }]}
      rows={[
        ...AREAS.map(([k, n], i) => [n, <LevelChip key={k} level={levelOf(role, i)} />, LEVEL_MEANING[levelOf(role, i)]]),
        ["Export and share reports", role.exportReports ? "Yes" : "No", ""],
        ["See full account numbers", role.fullAccountNumbers ? "Yes" : "No", ""],
      ]}
    />
  );
}

export function RolePage({ id, people }: { id: string; people: AccessPerson[] }) {
  const role = roleById(id);
  if (!role)
    return (
      <div className="space-y-4">
        <PageHeader title="Role not found" />
        <Link href="/settings/roles" className="text-fg-link underline">Back to roles</Link>
      </div>
    );
  const holders = role.id === "owner" ? people.filter((p) => p.is_platform_user && p.relationship === "self") : [];
  return (
    <div className="space-y-4">
      <p>
        <Link href="/settings/roles" className="text-fg-link underline">Back to roles</Link>
      </p>
      <PageHeader title={role.name} description={`${role.who === "household" ? "For household members" : "For people outside the household"} · Built in, cannot be changed`} />
      <p>{role.desc}</p>
      <NotAvailableYet>{NOT_STORED_ROLES}</NotAvailableYet>
      <ProtoCard title="What this role can do">
        <PermissionRows role={role} />
      </ProtoCard>
      <ProtoCard title="People with this role">
        <ProtoTable
          caption="People using this role"
          columns={[{ h: "Person" }, { h: "Belongs to" }, { h: "Action" }]}
          empty="Nobody has this role yet."
          rows={holders.map((p) => [
            p.display_name,
            "Household member",
            <LinkButton key="a" href={`/settings/user/${p.id}`}>
              Open<span className="sr-only"> {p.display_name}</span>
            </LinkButton>,
          ])}
        />
      </ProtoCard>
    </div>
  );
}

export function UserPage({ id, people }: { id: string; people: AccessPerson[] }) {
  const p = people.find((x) => x.id === id);
  if (!p)
    return (
      <div className="space-y-4">
        <PageHeader title="Person not found" />
        <Link href="/settings/access" className="text-fg-link underline">Back to people with access</Link>
      </div>
    );
  const owner = p.relationship === "self";
  const role = owner ? roleById("owner") : undefined;
  const unknown = <span className="text-fg-secondary">Not stored yet</span>;
  const rows: [string, ReactNode][] = [
    ["Person", p.display_name],
    ["Email", unknown],
    ["Belongs to", p.in_household ? "Household member" : "Outside the household"],
    ["Role", owner ? "Owner" : unknown],
    ["Can see", p.in_household ? "All household records" : unknown],
    ["Access ends", unknown],
    ["Second sign-in step", unknown],
    ["Last signed in", unknown],
    ["Status", p.active ? "Active" : "Inactive"],
  ];
  return (
    <div className="space-y-4">
      <p>
        <Link href="/settings/access" className="text-fg-link underline">Back to people with access</Link>
      </p>
      <PageHeader title={p.display_name} description={`${p.in_household ? "Household member" : "Outside the household"}${owner ? " · Owner" : ""}`} />
      <div className="grid gap-3 lg:grid-cols-2">
        <ProtoCard title="Access">
          <KeyValue rows={rows} />
        </ProtoCard>
        <ProtoCard title="Extra rules for this person">
          <KeyValue rows={[["May export or share reports", unknown], ["May see full account numbers", unknown]]} />
        </ProtoCard>
      </div>
      <NotAvailableYet>Pausing, removing, previewing and changing a person&apos;s role or end date are not available yet.</NotAvailableYet>
      <ProtoCard title="What this person can do">
        {role ? (
          <PermissionRows role={role} />
        ) : (
          <p className="text-fg-secondary">
            This depends on their role, which is not stored yet. <Link href="/settings/roles" className="text-fg-link underline">See the built-in roles</Link>.
          </p>
        )}
      </ProtoCard>
      <ProtoCard title="Recent activity">
        <p>Nothing recorded yet.</p>
      </ProtoCard>
    </div>
  );
}

export function AccessLogPage() {
  return (
    <div className="space-y-4">
      <PageHeader title="Access log" />
      <AccessTabs current="log" />
      <p className="max-w-reading text-fg-secondary">
        Every change to who can see what, and the sign-ins of people outside the household. It cannot be edited or turned off.
      </p>
      <NotAvailableYet>The access log is not stored yet, so there is nothing to list.</NotAvailableYet>
      <ProtoCard title="Access log">
        <ProtoTable caption="Access changes, newest first" columns={[{ h: "Date" }, { h: "Who" }, { h: "What happened" }]} rows={[]} empty="Nothing recorded yet." />
      </ProtoCard>
    </div>
  );
}
