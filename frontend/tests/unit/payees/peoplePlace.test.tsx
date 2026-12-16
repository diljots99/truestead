import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const f05 = vi.fn();
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));
const POST = vi.fn();
const PATCH = vi.fn();
vi.mock("@/lib/api/client", () => ({
  api: { POST: (...a: unknown[]) => POST(...a), PATCH: (...a: unknown[]) => PATCH(...a) },
  csrfToken: () => "t",
  newIdempotencyKey: () => "k",
}));
const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/components/payees/PayeeDetail", () => ({
  PayeeDetail: ({ person, onClose, onChanged }: { person: { name: string }; onClose: () => void; onChanged: () => void }) => (
    <div>
      Detail of {person.name}
      <button onClick={onChanged}>changed</button>
      <button onClick={onClose}>close detail</button>
    </div>
  ),
}));
vi.mock("@/components/rules/ApplyPreviewDialog", () => ({
  ApplyPreviewDialog: ({ ruleName, onDone }: { ruleName: string; onDone: (n: number) => void }) => (
    <button onClick={() => onDone(3)}>apply {ruleName}</button>
  ),
}));
vi.mock("@/components/rules/RuleEditor", () => ({
  RuleEditor: ({ onSaved }: { onSaved: (r: unknown) => void }) => (
    <button onClick={() => onSaved({ id: "new", name: "Added", conditions: [], category_id: null, usage_count: 0 })}>save rule</button>
  ),
}));

import { PeopleManager } from "@/components/accounts/PeopleManager";
import { PayeeNamesScreen, PayeesScreen } from "@/components/peopleplace/PayeesScreen";
import { ProposalsScreen } from "@/components/peopleplace/ProposalsScreen";
import { RulesScreen } from "@/components/peopleplace/RulesScreen";

const ok = (data: unknown) => ({ ok: true, data });
const bad = (message: string) => ({ ok: false, message });
const payee = (n: number, over: Record<string, unknown> = {}) => ({
  id: `p${n}`,
  name: `Payee ${n}`,
  roles: [],
  upi_ids: [],
  name_variants: [],
  entry_count: n,
  balance: null,
  ...over,
});
const page = (results: unknown[], count = results.length) => ok({ count, page: 1, page_size: 25, results });

beforeEach(() => {
  f05.mockReset();
  POST.mockReset();
  PATCH.mockReset();
  refresh.mockReset();
});

describe("PayeesScreen", () => {
  it("lists, searches, opens a payee, pages and retries a failure", async () => {
    const user = userEvent.setup();
    f05.mockResolvedValueOnce(bad("Offline"));
    f05.mockResolvedValue(page([payee(1, { roles: ["landlord"], upi_ids: [{ value: "a@b" }] }), payee(2)], 60));
    render(<PayeesScreen canEdit />);
    await user.click(await screen.findByRole("button", { name: "Try again" }));
    expect(await screen.findByText("a@b")).toBeInTheDocument();
    expect(screen.getByText("No role yet")).toBeInTheDocument();
    expect(screen.getByText("None yet")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Next" }));
    expect(await screen.findByText("Page 2 of 3")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Previous" }));
    await user.type(screen.getByLabelText("Search by name or UPI id"), "tea");
    await user.click(screen.getByRole("button", { name: "Search" }));
    await waitFor(() => expect(f05.mock.calls.at(-1)?.[1]).toContain("tea"));
    await user.click(await screen.findByRole("button", { name: /^Add UPI id\s*for\s*Payee 1$/ }));
    expect(screen.getByText("Detail of Payee 1")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "changed" }));
    await user.click(screen.getByRole("button", { name: "close detail" }));
    expect(screen.queryByText("Detail of Payee 1")).not.toBeInTheDocument();
  });

  it("words the empty list for owner and viewer, and offers only Open to a viewer", async () => {
    f05.mockResolvedValue(page([]));
    const owner = render(<PayeesScreen canEdit />);
    expect(await screen.findByText(/to list everyone you pay/)).toBeInTheDocument();
    owner.unmount();
    const viewer = render(<PayeesScreen canEdit={false} />);
    expect(await screen.findByText(/Ask the household owner/)).toBeInTheDocument();
    viewer.unmount();
    f05.mockResolvedValue(page([payee(1)]));
    render(<PayeesScreen canEdit={false} />);
    expect(await screen.findByRole("button", { name: /^Open\s*for\s*Payee 1$/ })).toBeInTheDocument();
  });

  it("ignores an answer that arrives after it is gone", async () => {
    f05.mockResolvedValue(page([]));
    render(<PayeesScreen canEdit />).unmount();
    await Promise.resolve();
  });

  it("adds people from payments until nothing is left", async () => {
    const user = userEvent.setup();
    const seeds = [
      { people_created: 2, remaining: 5, read: 500 },
      { people_created: 0, remaining: 1, read: 500 },
      { people_created: 1, remaining: 9, read: 0 },
    ];
    f05.mockImplementation(async (method: string) => (method === "POST" ? ok(seeds.shift()) : page([payee(1)])));
    render(<PayeesScreen canEdit />);
    await user.click(screen.getByRole("button", { name: "Add people from my payments" }));
    expect(await screen.findByText("Added 3 people from your payments.")).toBeInTheDocument();
  });

  it("stops when seeding makes no progress, and shows a failure", async () => {
    const user = userEvent.setup();
    let posts = 0;
    f05.mockImplementation(async (method: string) => {
      if (method !== "POST") return page([payee(1)]);
      posts += 1;
      return posts <= 2 ? ok({ people_created: 0, remaining: 4, read: 10 }) : bad("No");
    });
    render(<PayeesScreen canEdit />);
    const button = screen.getByRole("button", { name: "Add people from my payments" });
    await user.click(button);
    expect(await screen.findByText("Everyone is already in the list.")).toBeInTheDocument();
    await user.click(button);
    expect(await screen.findByText("No")).toBeInTheDocument();
  });
});

describe("PayeeNamesScreen", () => {
  it("shows loading, failure and empty states", async () => {
    f05.mockResolvedValueOnce(bad("Offline"));
    const failed = render(<PayeeNamesScreen />);
    expect(screen.getByText("Loading your payees…")).toBeInTheDocument();
    expect(await screen.findByText("Offline")).toBeInTheDocument();
    failed.unmount();
    f05.mockResolvedValueOnce(page([]));
    render(<PayeeNamesScreen />);
    expect(await screen.findByText("No names seen yet")).toBeInTheDocument();
  });

  it("offers no merge for a single name", async () => {
    f05.mockResolvedValue(page([payee(1, { balance: { amount: "10.00", currency: "INR", direction: "they_owe" }, entry_count: undefined })]));
    render(<PayeeNamesScreen />);
    expect(await screen.findByText("–")).toBeInTheDocument();
  });

  it("merges a payee into another and undoes it", async () => {
    const user = userEvent.setup();
    const posts: unknown[] = [bad("Cannot merge"), ok({ merge_id: "m1" }), bad("Cannot undo"), ok({})];
    f05.mockImplementation(async (method: string) => (method === "POST" ? posts.shift() : page([payee(1, { name_variants: ["P ONE", "P1"] }), payee(2)])));
    render(<PayeeNamesScreen />);
    const select = await screen.findByLabelText("Merge Payee 1 into");
    expect(screen.getByText("P ONE, P1")).toBeInTheDocument();
    await user.selectOptions(select, "p2");
    const merge = screen.getByRole("button", { name: /^Merge\s*Payee 1$/ });
    await user.click(merge);
    expect(await screen.findByRole("alert")).toHaveTextContent("Cannot merge");
    await user.click(merge);
    expect(await screen.findByText("Merged Payee 1 into Payee 2.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Undo merge" }));
    expect(await screen.findByText("Cannot undo")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Undo merge" }));
    expect(await screen.findByText("Merge undone.")).toBeInTheDocument();
  });
});

const condition = { field: "narration", operator: "contains", value: "TEA" };
const categories = [{ category_id: "c1", name: "Food" }] as never;

describe("ProposalsScreen", () => {
  const proposal = (id: string, over: Record<string, unknown> = {}) =>
    ({ id, name: `Rule ${id}`, conditions: [condition], category_id: "c1", conflict_flag: false, source: "history", ...over }) as never;

  it("says when there is nothing suggested", () => {
    render(<ProposalsScreen initial={[]} categories={categories} />);
    expect(screen.getByText("No suggested rules")).toBeInTheDocument();
  });

  it("accepts, applies, finishes and dismisses", async () => {
    const user = userEvent.setup();
    f05.mockResolvedValueOnce(bad("Nope"));
    render(
      <ProposalsScreen
        initial={[proposal("1", { conflict_flag: true }), proposal("2", { source: "assistant", category_id: "gone" }), proposal("3")]}
        categories={categories}
      />,
    );
    expect(screen.getByText("this category")).toBeInTheDocument();
    expect(screen.getByText("Suggested by your assistant.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Accept\s*Rule 1$/ }));
    expect(await screen.findByText("Nope")).toBeInTheDocument();
    f05.mockResolvedValue(ok({ id: "r" }));
    await user.click(screen.getByRole("button", { name: /^Accept\s*Rule 1$/ }));
    await user.click(await screen.findByRole("button", { name: "apply Rule 1" }));
    expect(screen.queryByText("Rule saved.")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Accept\s*Rule 2$/ }));
    await user.click(await screen.findByRole("button", { name: "Done" }));
    f05.mockResolvedValueOnce(bad("Still no"));
    await user.click(screen.getByRole("button", { name: /^Not now\s*Rule 3$/ }));
    expect(await screen.findByText("Still no")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Not now\s*Rule 3$/ }));
    expect(await screen.findByText("No suggested rules")).toBeInTheDocument();
  });
});

describe("RulesScreen", () => {
  const rule = (id: string, category_id: string | null) =>
    ({ id, name: `Rule ${id}`, conditions: [condition, condition], category_id, usage_count: 2 }) as never;

  it("applies, deletes and adds rules", async () => {
    const user = userEvent.setup();
    f05.mockResolvedValueOnce(bad("Cannot delete"));
    f05.mockResolvedValue(ok({}));
    render(<RulesScreen initial={[rule("1", "c1"), rule("2", null)]} categories={categories} />);
    expect(screen.getByText("A split")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "apply Rule 1" }));
    expect(screen.getByText("Changed 3 earlier lines.")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Delete\s*Rule 1$/ }));
    expect(await screen.findByText("Cannot delete")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Delete\s*Rule 1$/ }));
    expect(await screen.findByText(/Deleted “Rule 1”/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Delete\s*Rule 2$/ }));
    expect(await screen.findByText("No rules of your own yet")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "save rule" }));
    expect(screen.getByRole("button", { name: /^Delete\s*Added$/ })).toBeInTheDocument();
  });
});

describe("PeopleManager", () => {
  const person = (id: string, over: Record<string, unknown> = {}) =>
    ({ id, display_name: `Person ${id}`, relationship: null, in_household: true, active: true, is_platform_user: false, ...over }) as never;

  it("explains itself when empty and read only", () => {
    render(<PeopleManager people={[]} canEdit={false} />);
    expect(screen.getByText(/No people yet/)).toBeInTheDocument();
    expect(screen.getByText(/Only the household owner/)).toBeInTheDocument();
  });

  it("lists members in the new design and switches them on and off", async () => {
    const user = userEvent.setup();
    PATCH.mockResolvedValueOnce({ error: { detail: "Not allowed" } });
    PATCH.mockResolvedValue({});
    render(
      <PeopleManager
        proto
        canEdit
        people={[person("1", { relationship: "self", is_platform_user: true }), person("2", { active: false, in_household: false }), person("3")]}
      />,
    );
    expect(screen.getByText("Owner")).toBeInTheDocument();
    expect(screen.getAllByText("Myself")[0]).toBeInTheDocument();
    expect(screen.getByText(/outside your household/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Make active\s*Person 2$/ }));
    expect(await screen.findByText("Not allowed")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /^Make inactive\s*Person 3$/ }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
  });

  it("lists people in the old design", () => {
    render(
      <PeopleManager
        canEdit
        people={[
          person("1", { relationship: "spouse", is_platform_user: true }),
          person("2", { active: false, in_household: false }),
          person("3"),
        ]}
      />,
    );
    expect(screen.getByText(/uses Truestead/)).toBeInTheDocument();
    expect(screen.getByText("Inactive")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Make inactive" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Make active" })).toBeInTheDocument();
  });

  it("validates, reports and adds a person", async () => {
    const user = userEvent.setup();
    POST.mockResolvedValueOnce({ error: {} });
    POST.mockResolvedValue({});
    render(<PeopleManager people={[]} canEdit proto />);
    await user.click(screen.getByRole("button", { name: "Add member" }));
    expect(screen.getByText("Enter the person's name.")).toBeInTheDocument();
    await user.type(screen.getByLabelText("Name"), "Asha");
    await user.click(screen.getByRole("button", { name: "Add member" }));
    expect(await screen.findByText(/Couldn't add the person/)).toBeInTheDocument();
    await user.selectOptions(screen.getByLabelText(/Relationship/), "friend");
    await user.click(screen.getByRole("checkbox"));
    await user.click(screen.getByRole("button", { name: "Add member" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls.at(-1)?.[1].body).toEqual({ display_name: "Asha", in_household: false, relationship: "friend" });
    POST.mockReturnValueOnce(new Promise(() => {}));
    fireEvent.change(screen.getByLabelText("Name"), { target: { value: "B" } });
    await user.click(screen.getByRole("button", { name: "Add member" }));
    expect(screen.getByRole("button", { name: "Adding…" })).toBeDisabled();
  });
});
