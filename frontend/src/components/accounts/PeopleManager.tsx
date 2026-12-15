"use client";

import { useRouter } from "next/navigation";
import { useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { Badge } from "@/components/ui/Display";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";

type Person = components["schemas"]["Person"];

const RELATIONSHIPS = ["self", "spouse", "parent", "child", "sibling", "other_family", "friend", "other"] as const;
const RELATIONSHIP_LABEL: Record<string, string> = {
  self: "Myself",
  spouse: "Spouse or partner",
  parent: "Parent",
  child: "Child",
  sibling: "Sibling",
  other_family: "Other family",
  friend: "Friend",
  other: "Other",
};

/** The people who can hold or bear an account, or owe you money. Nobody is ever deleted. */
export function PeopleManager({ people, canEdit, proto = false }: { people: Person[]; canEdit: boolean; proto?: boolean }) {
  const router = useRouter();
  const [name, setName] = useState("");
  const [relationship, setRelationship] = useState("");
  const [inHousehold, setInHousehold] = useState(true);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const key = useRef(newIdempotencyKey());

  async function add() {
    if (!name.trim()) {
      setProblem("Enter the person's name.");
      return;
    }
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST("/people", {
      params: { header: { "Idempotency-Key": key.current } },
      headers: { "X-CSRFToken": csrfToken() },
      body: {
        display_name: name.trim(),
        in_household: inHousehold,
        ...(relationship ? { relationship: relationship as "spouse" } : {}),
      },
    });
    setBusy(false);
    if (error) {
      setProblem(problemText(error, "Couldn't add the person. Check your connection and try again."));
      return;
    }
    key.current = newIdempotencyKey();
    setName("");
    setRelationship("");
    router.refresh();
  }

  async function toggleActive(person: Person) {
    setProblem(null);
    const { error } = await api.PATCH("/people/{personId}", {
      params: { path: { personId: person.id } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { active: !person.active },
    });
    if (error) {
      setProblem(problemText(error, "Couldn't change the person. Try again."));
      return;
    }
    router.refresh();
  }

  return (
    <div className="max-w-reading space-y-8">
      {problem ? (
        <Alert tone="danger" title="Not saved" live>
          {problem}
        </Alert>
      ) : null}
      {proto && people.length > 0 ? (
        <section aria-label="Members" className="rounded-card border border-line-subtle bg-surface p-4">
          <ul className="divide-y divide-line-subtle">
            {people.map((person) => (
              <li key={person.id} className="flex flex-wrap items-center justify-between gap-3 py-2">
                <span>
                  <b>{person.display_name}</b>
                  <span className="block text-sm text-fg-secondary">
                    {person.relationship ? RELATIONSHIP_LABEL[person.relationship] : "Relationship not set"}
                    {person.in_household ? "" : " · outside your household"}
                  </span>
                </span>
                <span className="flex flex-wrap items-center gap-2">
                  <Badge tone={person.relationship === "self" ? "info" : "neutral"}>{person.relationship === "self" ? "Owner" : "Member"}</Badge>
                  {!person.active ? <Badge>Inactive</Badge> : null}
                  {canEdit && !person.is_platform_user ? (
                    <button type="button" className={BUTTON_SECONDARY} onClick={() => void toggleActive(person)}>
                      {person.active ? "Make inactive" : "Make active"}
                      <span className="sr-only"> {person.display_name}</span>
                    </button>
                  ) : null}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ) : people.length === 0 ? (
        <p className="text-fg-secondary">No people yet. Add the people who hold or pay for your accounts.</p>
      ) : proto ? null : (
        <ul className="divide-y divide-line-subtle">
          {people.map((person) => (
            <li key={person.id} className="flex flex-wrap items-center gap-3 py-3">
              <span className="font-medium">{person.display_name}</span>
              <span className="text-sm text-fg-secondary">
                {person.relationship ? RELATIONSHIP_LABEL[person.relationship] : "Relationship not set"}
                {person.in_household ? "" : " · outside your household"}
                {person.is_platform_user ? " · uses Truestead" : ""}
              </span>
              {!person.active ? <span className="rounded-badge border border-line-subtle px-2 text-xs">Inactive</span> : null}
              {canEdit && !person.is_platform_user ? (
                <button type="button" className={`${BUTTON_SECONDARY} ml-auto`} onClick={() => void toggleActive(person)}>
                  {person.active ? "Make inactive" : "Make active"}
                </button>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {canEdit ? (
        <form
          id="add-member"
          className="space-y-4"
          noValidate
          onSubmit={(event) => {
            event.preventDefault();
            void add();
          }}
        >
          <h2 className="text-lg font-semibold">{proto ? "Add a member" : "Add a person"}</h2>
          <div className="space-y-1">
            <label htmlFor="person-name" className="block text-sm font-medium">
              Name
            </label>
            <input id="person-name" value={name} maxLength={120} onChange={(e) => setName(e.target.value)} className={FIELD} />
          </div>
          <div className="space-y-1">
            <label htmlFor="person-rel" className="block text-sm font-medium">
              Relationship <span className="font-normal text-fg-muted">(optional)</span>
            </label>
            <select id="person-rel" value={relationship} onChange={(e) => setRelationship(e.target.value)} className={FIELD}>
              <option value="">Not set</option>
              {RELATIONSHIPS.map((r) => (
                <option key={r} value={r}>
                  {RELATIONSHIP_LABEL[r]}
                </option>
              ))}
            </select>
          </div>
          <label className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={inHousehold} onChange={(e) => setInHousehold(e.target.checked)} />
            Lives in my household (their share counts in the household&apos;s figures)
          </label>
          <button type="submit" disabled={busy} aria-busy={busy || undefined} className={BUTTON_PRIMARY}>
            {busy ? "Adding…" : proto ? "Add member" : "Add person"}
          </button>
        </form>
      ) : (
        <p className="text-sm text-fg-muted">Only the household owner can add or change people.</p>
      )}
    </div>
  );
}
