"use client";

import { AccountForm, type InstitutionOption } from "@/components/accounts/AccountForm";
import { DepositForm, type Option } from "@/components/accounts/DepositTerms";
import type { PersonOption } from "@/components/accounts/ShareEditor";
import { Tabs } from "@/components/ui/Tabs";

/** Adding something new: an ordinary account, or a fixed or recurring deposit with its terms. */
export function NewAccountPanel({
  institutions,
  people,
  ownerPersonId,
  linkable,
  today,
}: {
  institutions: InstitutionOption[];
  people: PersonOption[];
  ownerPersonId: string;
  linkable: Option[];
  today: string;
}) {
  return (
    <Tabs
      label="What to add"
      tabs={[
        { id: "account", label: "An account" },
        { id: "deposit", label: "A fixed or recurring deposit" },
      ]}
      render={(id) =>
        id === "account" ? (
          <AccountForm institutions={institutions} people={people} ownerPersonId={ownerPersonId} today={today} />
        ) : (
          <DepositForm
            institutions={institutions}
            people={people}
            ownerPersonId={ownerPersonId}
            linkable={linkable}
            today={today}
          />
        )
      }
    />
  );
}
