import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DuesTable } from "@/components/cards/DuesTable";
import { ConnectorConsent } from "@/components/imports/ConnectorConsent";
import { MailboxSettings } from "@/components/imports/MailboxSettings";
import { PeriodsManager } from "@/components/ledger/PeriodsManager";
import { ShareManager } from "@/components/networth/ShareManager";
import { AccessPage, RolePage, UserPage } from "@/components/settings/AccessScreens";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push: vi.fn() }) }));

const POST = vi.fn();
vi.mock("@/lib/api/client", () => ({
  csrfToken: () => "t",
  newIdempotencyKey: () => "key",
  api: { POST: (...args: unknown[]) => POST(...args), PUT: vi.fn() },
}));

const fetchMock = vi.fn();
beforeEach(() => {
  refresh.mockReset();
  POST.mockReset().mockResolvedValue({});
  fetchMock.mockReset().mockResolvedValue({ ok: true, status: 200, json: () => Promise.resolve({}) });
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const bill = (over: object) => ({
  statement_id: "s1",
  account_id: "a1",
  card: { nickname: "Blue card", last4: "1234" },
  due_date: "2026-12-20",
  remaining: { amount: "10.00", currency: "INR" },
  status: "due",
  on_time: null,
  ...over,
});

describe("card dues table", () => {
  it("links each bill and says when a date or number is unknown", () => {
    render(
      <DuesTable
        bills={[
          bill({}),
          bill({ statement_id: "s2", card: { nickname: "Red card", last4: null }, due_date: null }),
        ] as never}
      />,
    );
    expect(screen.getByRole("link", { name: "Blue card" })).toHaveAttribute("href", "/cards/a1/bills/s1");
    expect(screen.getByRole("link", { name: "Red card" })).toBeInTheDocument();
    expect(screen.getByText("Unknown")).toBeInTheDocument();
  });
});

const grant = (over: object) => ({
  id: "g",
  client_name: "Helper",
  scopes: [] as string[],
  redaction: "standard",
  expires_at: "2026-12-31",
  revoked_at: null,
  last_used_at: null,
  ...over,
});

describe("assistant access table", () => {
  it("words each grant and revokes a live one", async () => {
    render(
      <ConnectorConsent
        proto
        grants={[
          grant({ id: "none", client_name: "Idle" }),
          grant({ id: "read", client_name: "Reader", scopes: ["readers:read", "statements:read_for_review"] }),
          grant({ id: "write", client_name: "Writer", scopes: ["readers:submit"], revoked_at: "2026-12-01" }),
        ]}
      />,
    );
    for (const words of ["Nothing", "Read only", "Read and propose changes", "Removed"]) {
      expect(screen.getAllByText(words).length).toBeGreaterThan(0);
    }
    await userEvent.click(screen.getByRole("button", { name: /Revoke\s*Idle/ }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
  });
});

describe("mailbox table", () => {
  it("shows status and trouble, and disconnects", async () => {
    render(
      <MailboxSettings
        proto
        mailboxes={[
          { id: "m1", provider: "imap", address: "a@example.test", status: "error", start_date: "2026-01-01", last_error: "No answer" },
          { id: "m2", provider: "imap", address: "b@example.test", status: "odd", start_date: "2026-01-01", senders: [{ sender_address: "bank@example.test", accepts: "statements" }] },
        ]}
      />,
    );
    expect(screen.getAllByText("No answer").length).toBeGreaterThan(0);
    await userEvent.click(screen.getByRole("button", { name: /Disconnect\s*a@example.test/ }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
  });
});

describe("month locking table", () => {
  const periods = [
    { month: "2026-11", state: "open" },
    { month: "2026-10", state: "locked" },
  ];

  it("locks, and asks why before unlocking", async () => {
    render(<PeriodsManager proto enabled periods={periods as never} />);
    await userEvent.click(screen.getByRole("button", { name: /^Lock\s*November 2026/ }));
    await userEvent.click(screen.getByRole("button", { name: /^Unlock\s*October 2026/ }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByLabelText(/Why are you unlocking/)).toBeNull();
    await userEvent.click(screen.getByRole("button", { name: /^Unlock\s*October 2026/ }));
    await userEvent.type(screen.getByLabelText(/Why are you unlocking/), "A late bill");
    await userEvent.click(screen.getByRole("button", { name: "Unlock month" }));
    await waitFor(() => expect(POST).toHaveBeenCalledTimes(2));
  });

  it("says to turn locking on first", () => {
    render(<PeriodsManager proto enabled={false} periods={periods as never} />);
    expect(screen.getByText("Turn locking on to lock it")).toBeInTheDocument();
  });

  it("draws a period the server sent without a month", () => {
    render(<PeriodsManager proto enabled periods={[{ state: "open" }] as never} />);
    expect(screen.getByText("Open")).toBeInTheDocument();
  });
});

describe("sharing table", () => {
  it("names people, or says someone, and stops sharing", async () => {
    const g = (id: string, person: string) => ({ id, grantee_person_id: person, granted_at: "2026-11-01", withdrawn_at: null, active: true });
    render(<ShareManager proto grants={[g("g1", "p1"), g("g2", "gone")]} candidates={[{ id: "p1", name: "Asha" }]} />);
    expect(screen.getByRole("button", { name: /Stop sharing\s*with this person/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Stop sharing\s*with Asha/ }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
  });
});

describe("access screens", () => {
  const person = (over: object) => ({
    id: "p1",
    display_name: "Asha",
    relationship: "self",
    in_household: true,
    is_platform_user: true,
    active: true,
    ...over,
  });
  const people = [
    person({}),
    person({ id: "p2", display_name: "Ravi", relationship: "spouse" }),
    person({ id: "p3", display_name: "Meera", relationship: "other", in_household: false, active: false }),
  ] as never;

  it("handles a failed load, an unknown role and an unknown person", () => {
    render(
      <>
        <AccessPage people={null} />
        <RolePage id="nope" people={people} />
        <UserPage id="nope" people={people} />
      </>,
    );
    expect(screen.getByText("Role not found")).toBeInTheDocument();
    expect(screen.getByText("Person not found")).toBeInTheDocument();
  });

  it("says when a role is for people outside the household", () => {
    render(<RolePage id="accountant" people={people} />);
    expect(screen.getByText(/For people outside the household/)).toBeInTheDocument();
  });

  it("lists everyone, and shows what is known about each", () => {
    render(
      <>
        <AccessPage people={people} />
        <RolePage id="owner" people={people} />
        <UserPage id="p1" people={people} />
        <UserPage id="p3" people={people} />
      </>,
    );
    expect(screen.getAllByText("Outside the household").length).toBeGreaterThan(0);
    expect(screen.getAllByText("Inactive").length).toBeGreaterThan(0);
  });
});
