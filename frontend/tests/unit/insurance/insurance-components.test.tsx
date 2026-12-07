import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ClaimTimeline } from "@/components/insurance/ClaimTimeline";
import { CoverageSummary } from "@/components/insurance/CoverageSummary";
import { DueList } from "@/components/insurance/DueList";
import { GrantList } from "@/components/insurance/GrantList";
import { InsuranceNav } from "@/components/insurance/InsuranceNav";
import { PolicyCard } from "@/components/insurance/PolicyCard";
import { PolicyForm } from "@/components/insurance/PolicyForm";
import { StatusBadge } from "@/components/insurance/StatusBadge";
import { WaitingPeriodTimeline } from "@/components/insurance/WaitingPeriodTimeline";
import type { ClaimRow, CoverageData, DueRow, GrantRow, PolicyCard as Card } from "@/lib/insurance";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

afterEach(() => {
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
  refresh.mockClear();
});

const card: Card = {
  id: "p1",
  policy_type: "health_floater",
  insurer_name: "Sample Health Insurer",
  plan_name: "Family plan",
  number_last4: "5678",
  term_start_date: "2026-01-15",
  term_end_date: "2027-01-14",
  renewal_date: "2027-01-15",
  sum_assured: "1000000.00",
  sum_assured_status: "Known",
  status: "active",
  status_label: "Active",
  voided: false,
  insured: [{ person_id: "a", name: "Asha", role: "insured_member" }],
};

describe("PolicyCard", () => {
  it("shows the insurer, masked number, sum insured and status in words", () => {
    render(
      <ul>
        <PolicyCard policy={card} />
      </ul>,
    );
    expect(screen.getByRole("link", { name: /Sample Health Insurer, Family plan/ })).toHaveAttribute(
      "href",
      "/insurance/p1",
    );
    expect(screen.getByText(/number ending 5678/)).toBeInTheDocument();
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByText("Asha")).toBeInTheDocument();
    expect(screen.getByText("14 Jan 2027")).toBeInTheDocument();
  });

  it("says Unknown instead of zero when nothing is recorded", () => {
    render(
      <ul>
        <PolicyCard
          policy={{
            ...card,
            plan_name: null,
            number_last4: null,
            sum_assured: null,
            term_end_date: null,
            insured: [],
          }}
        />
      </ul>,
    );
    expect(screen.getAllByText("Unknown").length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText("Not recorded")).toBeInTheDocument();
  });
});

describe("small pieces", () => {
  it("lists the insurance pages", () => {
    render(<InsuranceNav />);
    expect(screen.getByRole("link", { name: "Renewals" })).toHaveAttribute("href", "/insurance/renewals");
  });

  it("shows a status as a word", () => {
    render(<StatusBadge status="lapsed" label="Lapsed" />);
    expect(screen.getByText("Lapsed")).toBeInTheDocument();
  });

  it("lists waiting periods, running or ended, or says there are none", () => {
    const base = { id: "w", person_id: null, starts_on: "2026-01-15", basis: "From the first start date" };
    const { rerender } = render(
      <WaitingPeriodTimeline
        periods={[
          { ...base, id: "1", kind: "initial", label: null, ends_on: "2026-02-14", running: false },
          { ...base, id: "2", kind: "mystery", label: "Named", ends_on: "2028-01-15", running: true },
          { ...base, id: "3", kind: "other_kind", label: null, ends_on: "2028-01-15", running: true },
        ]}
      />,
    );
    expect(screen.getByText("Initial wait")).toBeInTheDocument();
    expect(screen.getByText("Named")).toBeInTheDocument();
    expect(screen.getByText("other_kind")).toBeInTheDocument();
    expect(screen.getByText(/Ended on 14 Feb 2026/)).toBeInTheDocument();
    expect(screen.getAllByText(/Running until 15 Jan 2028/)).toHaveLength(2);
    rerender(<WaitingPeriodTimeline periods={[]} />);
    expect(screen.getByText(/No waiting periods recorded/)).toBeInTheDocument();
  });
});

const dues: DueRow[] = [
  {
    id: "d1",
    period_label: "2026-27",
    due_date: "2026-12-15",
    amount: "24000.00",
    paid_amount: "0.00",
    grace_end_date: "2027-01-14",
    status: "upcoming",
  },
  {
    id: "d2",
    period_label: null,
    due_date: "2025-12-15",
    amount: "24000.00",
    paid_amount: "24000.00",
    grace_end_date: null,
    status: "paid",
  },
  {
    id: "d3",
    period_label: null,
    due_date: "2025-06-15",
    amount: "1.00",
    paid_amount: "0",
    grace_end_date: null,
    status: "weird",
  },
];

describe("DueList", () => {
  it("says when there is no schedule", () => {
    render(<DueList dues={[]} />);
    expect(screen.getByText(/No premium schedule yet/)).toBeInTheDocument();
  });

  it("finds a payment and matches it", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => [
          {
            entry_id: "e1",
            entry_date: "2026-12-14",
            description: "Premium",
            amount: "24000.00",
            reason: "the amount matches",
          },
        ],
      })
      .mockResolvedValueOnce({ ok: true, json: async () => ({}) });
    vi.stubGlobal("fetch", fetchMock);
    render(<DueList dues={dues} />);
    expect(screen.getByText("Paid")).toBeInTheDocument();
    expect(screen.getByText("weird")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Find the payment" })[0]);
    await userEvent.click(await screen.findByRole("button", { name: "Match this payment" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/insurance/premium-dues/d1/payments");
  });

  it("says nothing matched, also when the lookup fails", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: false }));
    render(<DueList dues={[dues[0]]} />);
    await userEvent.click(screen.getByRole("button", { name: "Find the payment" }));
    expect(await screen.findByText(/No payment in your records looks like this one/)).toBeInTheDocument();
  });

  it("shows why a match was refused", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce({
        ok: true,
        json: async () => [
          { entry_id: "e1", entry_date: "2026-12-14", description: "P", amount: "1.00", reason: "r" },
        ],
      })
      .mockResolvedValueOnce({
        ok: false,
        json: async () => ({ detail: "That payment is already matched." }),
      });
    vi.stubGlobal("fetch", fetchMock);
    render(<DueList dues={[dues[0]]} />);
    await userEvent.click(screen.getByRole("button", { name: "Find the payment" }));
    await userEvent.click(await screen.findByRole("button", { name: "Match this payment" }));
    expect(await screen.findByText("That payment is already matched.")).toBeInTheDocument();
  });
});

const coverage: CoverageData = {
  as_of: "2026-11-30",
  people: [
    {
      person_id: "a",
      name: "Asha",
      life: [
        {
          policy_id: "p",
          label: "Life",
          kind: "life",
          sum_assured: "5000000.00",
          sum_assured_status: "Known",
          note: null,
        },
      ],
      health: [
        {
          policy_id: "q",
          label: "Health",
          kind: "health",
          sum_assured: null,
          sum_assured_status: "Unknown",
          note: null,
        },
      ],
      personal_accident: [],
      critical_illness: [],
      no_health_cover: false,
      no_health_cover_text: null,
    },
    {
      person_id: "b",
      name: "Ravi",
      life: [],
      health: [],
      personal_accident: [],
      critical_illness: [],
      no_health_cover: true,
      no_health_cover_text: "No health cover recorded",
    },
  ],
  assets: [
    { label: "Car", insured: true, until: "2027-01-14", uninsured_since: null, note: null },
    { label: "Bike", insured: true, until: null, uninsured_since: null, note: null },
    { label: "Phone", insured: false, uninsured_since: "2026-05-01", until: null, note: null },
    { label: "Laptop", insured: false, uninsured_since: null, until: null, note: null },
  ],
  targets: [
    {
      id: "t1",
      cover_type: "life",
      label: "Life target",
      target_amount: null,
      target_status: "Unknown",
      missing_inputs: ["annual income"],
      cover: "5000000.00",
      difference: null,
    },
    {
      id: "t2",
      cover_type: "health",
      label: "Health target",
      target_amount: "2500000.00",
      target_status: "Known",
      missing_inputs: [],
      cover: null,
      difference: null,
    },
  ],
  excluded_note: "These policies have an unknown sum insured and are left out of totals.",
};

describe("CoverageSummary", () => {
  it("shows people, assets and targets without advice", () => {
    render(<CoverageSummary data={coverage} />);
    expect(screen.getByText("No health cover recorded")).toBeInTheDocument();
    expect(screen.getByText(/sum insured not recorded/)).toBeInTheDocument();
    expect(screen.getByText(/Car: insured until 14 Jan 2027/)).toBeInTheDocument();
    expect(screen.getByText(/Bike: insured$/)).toBeInTheDocument();
    expect(screen.getByText(/Phone: not insured since 1 May 2026/)).toBeInTheDocument();
    expect(screen.getByText(/Laptop: not insured$/)).toBeInTheDocument();
    expect(screen.getByText(/Unknown until we have: annual income/)).toBeInTheDocument();
    expect(screen.getByText(/left out of totals/)).toBeInTheDocument();
  });

  it("copes with no assets, no targets and no note", () => {
    render(<CoverageSummary data={{ ...coverage, assets: [], targets: [], excluded_note: null }} />);
    expect(screen.getByText("No insured assets recorded.")).toBeInTheDocument();
    expect(screen.queryByText("Your targets")).not.toBeInTheDocument();
  });
});

const claim: ClaimRow = {
  id: "c1",
  policy_id: "p1",
  event_date: "2026-11-10",
  claim_kind: "reimbursement",
  provider_name: "Sample Hospital",
  claimed_amount: "62000.00",
  status: "settled",
  settled_amount: "55500.00",
  out_of_pocket: "6500.00",
  events: [
    { id: "e1", kind: "filed", occurred_on: "2026-11-10", amount: "62000.00", deduction_reason: null },
    {
      id: "e2",
      kind: "settled",
      occurred_on: "2026-11-20",
      amount: "55500.00",
      deduction_reason: "Room rent cap",
    },
    { id: "e3", kind: "odd", occurred_on: "2026-11-21", amount: null, deduction_reason: null },
  ],
};

describe("ClaimTimeline", () => {
  it("shows the steps, what was paid and what is left to you", () => {
    render(
      <ClaimTimeline
        claims={[
          claim,
          { ...claim, id: "c2", provider_name: null, settled_amount: null, status: "mystery", events: [] },
        ]}
      />,
    );
    expect(screen.getByText(/Room rent cap/)).toBeInTheDocument();
    expect(screen.getByText(/left to you/)).toBeInTheDocument();
    expect(screen.getByText("mystery")).toBeInTheDocument();
  });

  it("says there are no claims", () => {
    render(<ClaimTimeline claims={[]} />);
    expect(screen.getByText("No claims recorded.")).toBeInTheDocument();
  });
});

const grant: GrantRow = {
  id: "g1",
  grantee_person_id: "x",
  expires_at: "2027-02-01T00:00:00Z",
  status: "active",
  areas: [
    { policy_id: "p1", area: "details", access: "read" },
    { policy_id: "p1", area: "claims", access: "read_write" },
  ],
};

describe("GrantList", () => {
  it("says nothing is shared", () => {
    render(<GrantList grants={[]} names={{}} />);
    expect(screen.getByText(/You have not shared any policy/)).toBeInTheDocument();
  });

  it("withdraws access", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
    vi.stubGlobal("fetch", fetchMock);
    render(
      <GrantList
        grants={[grant, { ...grant, id: "g2", status: "revoked", expires_at: null, grantee_person_id: "y" }]}
        names={{ x: "Meera" }}
      />,
    );
    expect(screen.getByText(/Meera: Active, until 1 Feb 2027/)).toBeInTheDocument();
    expect(screen.getByText(/Someone: Withdrawn/)).toBeInTheDocument();
    expect(screen.getAllByText(/Claims \(view and change\)/)).toHaveLength(2);
    await userEvent.click(screen.getByRole("button", { name: "Withdraw access" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/insurance/grants/g1/revoke");
  });

  it("shows why withdrawing failed", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, json: async () => ({ detail: "Only the owner can do this." }) }),
    );
    render(<GrantList grants={[grant]} names={{}} />);
    await userEvent.click(screen.getByRole("button", { name: "Withdraw access" }));
    expect(await screen.findByText("Only the owner can do this.")).toBeInTheDocument();
  });
});

describe("PolicyForm", () => {
  it("sends only what was filled in", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
    vi.stubGlobal("fetch", fetchMock);
    render(
      <PolicyForm
        people={[
          { id: "a", display_name: "Asha" },
          { id: "b", display_name: "Ravi" },
        ]}
      />,
    );
    await userEvent.selectOptions(screen.getByLabelText("Policy holder"), "b");
    await userEvent.selectOptions(screen.getByLabelText("Type of policy"), "health_floater");
    await userEvent.type(screen.getByLabelText("Insurer"), "Sample Health Insurer");
    await userEvent.type(screen.getByLabelText("Term starts"), "2026-01-15");
    await userEvent.click(screen.getByRole("button", { name: "Add policy" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(body).toMatchObject({
      policy_type: "health_floater",
      proposer_person_id: "b",
      term_end_date: null,
    });
    expect(body.number).toBeUndefined();
    expect(body.premium).toBeUndefined();
  });

  it("sends number, sum insured and premium when given, and shows a refusal", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: false,
      json: async () => ({ detail: "A policy with this number is already recorded." }),
    });
    vi.stubGlobal("fetch", fetchMock);
    render(<PolicyForm people={[]} />);
    await userEvent.type(screen.getByLabelText("Insurer"), "Sample Life Insurer");
    await userEvent.type(screen.getByLabelText("Policy number"), "POL-1234-5678");
    await userEvent.type(screen.getByLabelText("Term starts"), "2026-01-15");
    await userEvent.type(screen.getByLabelText("Term ends"), "2027-01-14");
    await userEvent.type(screen.getByLabelText("Sum insured"), "1000000");
    await userEvent.type(screen.getByLabelText("Yearly premium"), "24000");
    await userEvent.click(screen.getByRole("button", { name: "Add policy" }));
    expect(await screen.findByText(/already recorded/)).toBeInTheDocument();
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(body).toMatchObject({
      number: "POL-1234-5678",
      sum_assured: "1000000",
      premium: { amount: "24000", frequency: "yearly", first_due_date: "2026-01-15" },
    });
  });
});
