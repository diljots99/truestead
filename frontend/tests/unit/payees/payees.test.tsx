import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const f05 = vi.fn();
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));

import { AccountUpiIds } from "@/components/accounts/AccountUpiIds";
import { EntryAssociations } from "@/components/payees/EntryAssociations";
import { MergePayee } from "@/components/payees/MergePayee";
import { PayeeDetail } from "@/components/payees/PayeeDetail";
import { PayeesTable } from "@/components/payees/PayeesTable";
import type { PayeeEntry, PayeeRow } from "@/lib/payees";

const ok = (data: unknown) => Promise.resolve({ ok: true, data });
const bad = (message: string) => Promise.resolve({ ok: false, message });

function person(n: number, over: Partial<PayeeRow> = {}): PayeeRow {
  return {
    id: `p${n}`,
    name: `Person ${n}`,
    notes: "",
    roles: [],
    upi_ids: [],
    name_variants: [],
    entry_count: n,
    last_seen: "2026-11-09",
    balance: null,
    ...over,
  };
}

const page = (rows: PayeeRow[], count = rows.length) => ({ count, page: 1, page_size: 25, results: rows });

function entry(over: Partial<PayeeEntry> = {}): PayeeEntry {
  return {
    entry_id: "e1",
    date: "2026-11-01",
    narration: "UPI sample narration",
    amount: "1000.0000",
    currency: "INR",
    direction: "out",
    associations: [],
    ...over,
  };
}

beforeEach(() => {
  f05.mockReset();
});

describe("PayeesTable", () => {
  it("lists people with roles, UPI ids, counts, last seen and what is owed", async () => {
    f05.mockImplementation(() =>
      ok(
        page([
          person(1, {
            roles: ["friend", "lender"],
            upi_ids: [
              { id: "u1", value: "a@bank" },
              { id: "u2", value: "b@bank" },
            ],
            balance: { amount: "700.0000", currency: "INR", direction: "they_owe_you" },
          }),
          person(2, { upi_ids: [{ id: "u3", value: "c@bank" }], last_seen: null, entry_count: null }),
          person(3),
        ]),
      ),
    );
    render(<PayeesTable canEdit />);
    expect(await screen.findByText("Person 1")).toBeInTheDocument();
    expect(screen.getByText("a@bank and 1 more")).toBeInTheDocument();
    expect(screen.getByText("c@bank")).toBeInTheDocument();
    expect(screen.getByText("Owes you ₹700.00")).toBeInTheDocument();
    expect(screen.getByText("Never")).toBeInTheDocument();
    expect(screen.getAllByText("No role yet").length).toBeGreaterThan(0);
    expect(screen.getByText("3 people")).toBeInTheDocument();
    expect(f05.mock.calls[0][1]).toBe("/payees?page=1&page_size=25&ordering=-entries");
  });

  it("says plainly when it cannot load, and retries", async () => {
    f05.mockImplementationOnce(() => bad("We couldn't load your people. Check your connection, then try again."));
    f05.mockImplementation(() => ok(page([person(1)])));
    render(<PayeesTable canEdit />);
    expect(await screen.findByRole("alert")).toHaveTextContent(/couldn't load your people/);
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Person 1")).toBeInTheDocument();
  });

  it("tells a member nothing is editable, and an empty list how to start", async () => {
    f05.mockImplementation(() => ok(page([])));
    render(<PayeesTable canEdit={false} />);
    expect(await screen.findByText(/Ask the household owner/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Add people from my payments/ })).not.toBeInTheDocument();
  });

  it("shows the owner how to start when the list is empty", async () => {
    f05.mockImplementation(() => ok(page([])));
    render(<PayeesTable canEdit />);
    expect(await screen.findByText(/Add people from my payments/, { selector: "p" })).toBeInTheDocument();
  });

  it("searches, filters by role, sorts and pages on the server", async () => {
    f05.mockImplementation(() => ok(page([person(1)], 60)));
    render(<PayeesTable canEdit />);
    await screen.findByText("Person 1");
    await userEvent.type(screen.getByLabelText("Search by name or UPI id"), "ana");
    await userEvent.click(screen.getByRole("button", { name: "Search" }));
    await userEvent.selectOptions(screen.getByLabelText("Role"), "rent");
    await userEvent.click(screen.getByRole("button", { name: /Payments/ }));
    await userEvent.click(screen.getByRole("button", { name: "Next" }));
    await waitFor(() => expect(f05.mock.calls.at(-1)![1]).toContain("page=2"));
    await userEvent.click(screen.getByRole("button", { name: "Previous" }));
    const urls = f05.mock.calls.map((c) => c[1] as string);
    expect(urls.some((u) => u.includes("search=ana"))).toBe(true);
    expect(urls.some((u) => u.includes("role=rent"))).toBe(true);
    expect(urls.some((u) => u.includes("ordering=entries"))).toBe(true);
  });

  it("renames and re-tags a person in place, with the server's reason when refused", async () => {
    f05.mockImplementation((method: string) => (method === "GET" ? ok(page([person(1)])) : ok({})));
    render(<PayeesTable canEdit />);
    await screen.findByText("Person 1");
    await userEvent.click(screen.getByRole("button", { name: "Edit name for Person 1" }));
    const box = screen.getByLabelText("Name");
    await userEvent.clear(box);
    await userEvent.type(box, "Ana Sample");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(f05).toHaveBeenCalledWith("PATCH", "/payees/p1", { name: "Ana Sample" }));

    await userEvent.click(screen.getAllByRole("button", { name: /Edit roles/ })[0]);
    await userEvent.type(screen.getByLabelText("Roles"), "Friend, lender");
    f05.mockImplementationOnce(() => bad("Use at most 12 roles for one person."));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Use at most 12 roles");
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByLabelText("Roles")).not.toBeInTheDocument();
  });

  it("adds people from payments in batches until none remain", async () => {
    f05.mockImplementation((method: string, path: string) => {
      if (method === "GET") return ok(page([person(1)]));
      if (path === "/payees/seed") {
        const n = f05.mock.calls.filter((c) => c[1] === "/payees/seed").length;
        return ok(n === 1 ? { read: 500, people_created: 3, remaining: 10 } : { read: 10, people_created: 2, remaining: 0 });
      }
      return ok({});
    });
    render(<PayeesTable canEdit />);
    await screen.findByText("Person 1");
    await userEvent.click(screen.getByRole("button", { name: "Add people from my payments" }));
    expect(await screen.findByText("Added 5 people from your payments.")).toBeInTheDocument();
  });

  it("stops when payments cannot be read and nothing moves", async () => {
    const left = [9, 7, 7, 7];
    f05.mockImplementation((method: string, path: string) => {
      if (method === "GET") return ok(page([person(1)]));
      if (path === "/payees/seed") {
        const n = f05.mock.calls.filter((c) => c[1] === "/payees/seed").length;
        return ok({ read: 500, people_created: 0, remaining: left[n - 1] });
      }
      return ok({});
    });
    render(<PayeesTable canEdit />);
    await screen.findByText("Person 1");
    await userEvent.click(screen.getByRole("button", { name: "Add people from my payments" }));
    expect(await screen.findByText("Everyone is already in the list.")).toBeInTheDocument();
    expect(f05.mock.calls.filter((c) => c[1] === "/payees/seed")).toHaveLength(3);
  });

  it("says when everyone is already listed, and when reading fails", async () => {
    f05.mockImplementation((method: string, path: string) => {
      if (method === "GET") return ok(page([person(1)]));
      return path === "/payees/seed" ? ok({ read: 0, people_created: 0, remaining: 0 }) : ok({});
    });
    render(<PayeesTable canEdit />);
    await screen.findByText("Person 1");
    await userEvent.click(screen.getByRole("button", { name: "Add people from my payments" }));
    expect(await screen.findByText("Everyone is already in the list.")).toBeInTheDocument();
    f05.mockImplementation((method: string) => (method === "GET" ? ok(page([person(1)])) : bad("Try again in a moment.")));
    await userEvent.click(screen.getByRole("button", { name: "Add people from my payments" }));
    expect(await screen.findByText("Try again in a moment.")).toBeInTheDocument();
  });

  it("opens a person and closes the panel", async () => {
    f05.mockImplementation((method: string, path: string) => {
      if (path.includes("/entries")) return ok({ count: 0, results: [] });
      if (path.includes("/balance")) return ok({ currency: null, balance: null, direction: "settled", rows: [] });
      return ok(page([person(1)]));
    });
    render(<PayeesTable canEdit />);
    await userEvent.click(await screen.findByRole("button", { name: "Person 1" }));
    expect(await screen.findByRole("heading", { name: "Person 1", level: 2 })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Close" }));
    expect(screen.queryByRole("heading", { name: "Person 1", level: 2 })).not.toBeInTheDocument();
  });
});

describe("PayeeDetail", () => {
  const base = person(1, {
    name: "Ana Sample",
    notes: "met at work",
    name_variants: ["a sample", "ana s"],
    upi_ids: [{ id: "u1", value: "ana@bank" }],
  });

  function routes(over: Record<string, unknown> = {}) {
    f05.mockImplementation((method: string, path: string) => {
      if (path in over) return over[path];
      if (path.includes("/entries")) return ok({ count: 12, results: [entry(), entry({ entry_id: "e2", direction: "in", associations: [] })] });
      if (path.includes("/balance"))
        return ok({
          currency: "INR",
          balance: "700.0000",
          direction: "they_owe_you",
          rows: [
            { association_id: "a1", entry_id: "e1", date: "2026-10-01", kind: "lent", amount: "1000.0000", narration: "x", running: "1000.0000" },
            { association_id: "a2", entry_id: "e2", date: "2026-10-20", kind: "repaid_to_me", amount: "300.0000", narration: "y", running: "700.0000" },
          ],
        });
      return ok({});
    });
  }

  it("shows UPI ids, name variants, notes, the running balance and the payments", async () => {
    routes();
    render(<PayeeDetail person={base} canEdit onChanged={() => {}} onClose={() => {}} />);
    expect(await screen.findByText("Owes you ₹700.00")).toBeInTheDocument();
    expect(screen.getByText("a sample, ana s")).toBeInTheDocument();
    expect(screen.getByLabelText("Notes")).toHaveValue("met at work");
    expect(screen.getByText("Balance after")).toBeInTheDocument();
    expect(screen.getAllByText("₹1,000.00").length).toBeGreaterThan(0);
    expect(screen.getByText(/Page 1 of 2/)).toBeInTheDocument();
    expect(screen.getByText(/Received/)).toBeInTheDocument();
  });

  it("pages the payments", async () => {
    routes();
    render(<PayeeDetail person={base} canEdit onChanged={() => {}} onClose={() => {}} />);
    await screen.findByText(/Page 1 of 2/);
    await userEvent.click(screen.getByRole("button", { name: "Older" }));
    await screen.findByText(/Page 2 of 2/);
    await userEvent.click(screen.getByRole("button", { name: "Newer" }));
    await screen.findByText(/Page 1 of 2/);
  });

  it("adds, re-reads and removes a UPI id and saves notes", async () => {
    routes();
    const changed = vi.fn();
    render(<PayeeDetail person={base} canEdit onChanged={changed} onClose={() => {}} />);
    await screen.findByText(/Page 1/);
    await userEvent.type(screen.getByLabelText("Add a UPI id"), "new@bank");
    await userEvent.click(screen.getByRole("button", { name: "Add UPI id" }));
    await waitFor(() => expect(f05).toHaveBeenCalledWith("POST", "/payees/p1/upi-ids", { value: "new@bank" }));
    await userEvent.click(screen.getByRole("button", { name: "Re-read payments for ana@bank" }));
    await waitFor(() => expect(f05).toHaveBeenCalledWith("POST", "/upi-ids/u1/rescan", {}));
    await userEvent.click(screen.getByRole("button", { name: "Remove ana@bank" }));
    await waitFor(() => expect(f05).toHaveBeenCalledWith("DELETE", "/upi-ids/u1"));
    await userEvent.type(screen.getByLabelText("Notes"), " more");
    await userEvent.click(screen.getByRole("button", { name: "Save notes" }));
    await waitFor(() => expect(f05).toHaveBeenCalledWith("PATCH", "/payees/p1", { notes: "met at work more" }));
    expect(changed).toHaveBeenCalled();
  });

  it("shows the server's reason when an action is refused", async () => {
    routes({ "/payees/p1/upi-ids": bad("new@bank is already used by Bob.") });
    render(<PayeeDetail person={base} canEdit onChanged={() => {}} onClose={() => {}} />);
    await screen.findByText(/Page 1/);
    await userEvent.type(screen.getByLabelText("Add a UPI id"), "new@bank");
    await userEvent.click(screen.getByRole("button", { name: "Add UPI id" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("already used by Bob");
  });

  it.each([
    ["DELETE", "/upi-ids/u1", "Remove ana@bank"],
    ["POST", "/upi-ids/u1/rescan", "Re-read payments for ana@bank"],
    ["PATCH", "/payees/p1", "Save notes"],
  ])("reports a refused %s %s", async (_m, path, label) => {
    routes({ [path]: bad("Not allowed.") });
    render(<PayeeDetail person={base} canEdit onChanged={() => {}} onClose={() => {}} />);
    await screen.findByText(/Page 1/);
    await userEvent.click(screen.getByRole("button", { name: label }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Not allowed.");
  });

  it("reports a failed load of payments or balance", async () => {
    routes({ "/payees/p1/entries?page=1&page_size=10": bad("We couldn't load this.") });
    const { unmount } = render(<PayeeDetail person={base} canEdit onChanged={() => {}} onClose={() => {}} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("couldn't load");
    unmount();
    routes({ "/payees/p1/balance": bad("Balance failed.") });
    render(<PayeeDetail person={base} canEdit onChanged={() => {}} onClose={() => {}} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Balance failed.");
  });

  it("is read-only for members, and says when there is nothing yet", async () => {
    f05.mockImplementation((method: string, path: string) =>
      path.includes("/entries") ? ok({ count: 0, results: [] }) : ok({ currency: null, balance: null, direction: "settled", rows: [] }),
    );
    render(
      <PayeeDetail person={person(2, { upi_ids: [], name_variants: [], balance: { amount: "5", currency: "INR", direction: "you_owe_them" } })} canEdit={false} onChanged={() => {}} onClose={() => {}} />,
    );
    expect(await screen.findByText("No payments are linked to this person.")).toBeInTheDocument();
    expect(screen.getByText("No UPI id yet.")).toBeInTheDocument();
    expect(screen.getByText("No other names.")).toBeInTheDocument();
    expect(screen.getByText(/Nothing lent or repaid yet/)).toBeInTheDocument();
    expect(screen.getByLabelText("Notes")).toHaveAttribute("readonly");
    expect(screen.queryByRole("button", { name: "Save notes" })).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Add a UPI id")).not.toBeInTheDocument();
    expect(screen.queryByText("Merge into another person")).not.toBeInTheDocument();
  });

  it("shows Unknown for a running total it cannot give, and a unit when currency is missing", async () => {
    f05.mockImplementation((method: string, path: string) =>
      path.includes("/entries")
        ? ok({ count: 0, results: [] })
        : ok({
            currency: null,
            balance: null,
            direction: "unknown",
            rows: [{ association_id: "a1", entry_id: "e1", date: "2026-10-01", kind: "mystery", amount: "5.0000", narration: "x", running: null }],
          }),
    );
    render(<PayeeDetail person={person(3)} canEdit onChanged={() => {}} onClose={() => {}} />);
    expect(await screen.findByText("Unknown")).toBeInTheDocument();
    expect(screen.getByText("mystery")).toBeInTheDocument();
  });
});

describe("late answers", () => {
  it("are ignored once the screen is gone", async () => {
    const waiting: ((value: unknown) => void)[] = [];
    f05.mockImplementation(() => new Promise((resolve) => waiting.push(resolve)));
    render(<PayeesTable canEdit />).unmount();
    render(<PayeeDetail person={person(1)} canEdit onChanged={() => {}} onClose={() => {}} />).unmount();
    render(<AccountUpiIds accountId="a1" canEdit />).unmount();
    waiting.forEach((release) => release({ ok: true, data: { count: 0, results: [] } }));
    await Promise.resolve();
    expect(waiting.length).toBeGreaterThanOrEqual(4);
  });

  it("show a member the rows without edit buttons, and a payment with no direction", async () => {
    f05.mockImplementation((method: string, path: string) =>
      path.startsWith("/payees?")
        ? ok(page([person(1, { upi_ids: [{ id: "u1", value: "ana@bank" }] })]))
        : path.includes("/entries")
          ? ok({ count: 1, results: [entry({ direction: null })] })
          : ok({ currency: null, balance: null, direction: "settled", rows: [] }),
    );
    render(<PayeesTable canEdit={false} />);
    await userEvent.click(await screen.findByRole("button", { name: "Person 1" }));
    expect(screen.queryByRole("button", { name: /^Edit/ })).not.toBeInTheDocument();
    expect(await screen.findByText("UPI sample narration")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Re-read payments/ })).not.toBeInTheDocument();
  });
});

describe("EntryAssociations", () => {
  it("lists the parts of a payment and removes one", async () => {
    f05.mockImplementation(() => ok({}));
    const changed = vi.fn();
    const e = entry({
      associations: [
        { id: "a1", entry_id: "e1", payee_id: "p1", payee_name: "Ana", kind: "repaid_to_me", amount: "600.0000", note: "part loan", moves_balance: true },
        { id: "a2", entry_id: "e1", payee_id: "p1", payee_name: "Ana", kind: "shared_cost", amount: null, note: "", moves_balance: false },
        { id: "a3", entry_id: "e1", payee_id: "p1", payee_name: "Ana", kind: "mystery", amount: null, note: "", moves_balance: false },
      ],
    });
    render(<EntryAssociations entry={e} payeeId="p1" canEdit onChanged={changed} />);
    expect(screen.getByText("Repaid to me: ₹600.00 (part loan)")).toBeInTheDocument();
    expect(screen.getByText("Shared cost: all of it")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Remove" })[0]);
    await waitFor(() => expect(f05).toHaveBeenCalledWith("DELETE", "/associations/a1"));
    expect(changed).toHaveBeenCalled();
  });

  it("adds a part with an amount and a note, or all of the payment", async () => {
    f05.mockImplementation(() => ok({}));
    const changed = vi.fn();
    render(<EntryAssociations entry={entry()} payeeId="p1" canEdit onChanged={changed} />);
    expect(screen.getByText("No meaning added yet.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Add a meaning" }));
    await userEvent.selectOptions(screen.getByLabelText("What was it"), "repaid_to_me");
    await userEvent.type(screen.getByLabelText("Part of the payment"), "600");
    await userEvent.type(screen.getByLabelText("Note"), "part loan");
    await userEvent.click(screen.getByRole("button", { name: "Save meaning" }));
    await waitFor(() =>
      expect(f05).toHaveBeenCalledWith("POST", "/entries/e1/associations", {
        payee_id: "p1",
        kind: "repaid_to_me",
        amount: "600",
        note: "part loan",
      }),
    );
    await userEvent.click(screen.getByRole("button", { name: "Add a meaning" }));
    await userEvent.click(screen.getByRole("button", { name: "Save meaning" }));
    await waitFor(() =>
      expect(f05).toHaveBeenLastCalledWith("POST", "/entries/e1/associations", { payee_id: "p1", kind: "repaid_to_me" }),
    );
  });

  it("shows why a part was refused, cancels, and hides editing from members", async () => {
    f05.mockImplementation(() => bad("The parts add up to more than this payment."));
    const { rerender } = render(<EntryAssociations entry={entry()} payeeId="p1" canEdit onChanged={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Add a meaning" }));
    await userEvent.click(screen.getByRole("button", { name: "Save meaning" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("add up to more");
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByLabelText("What was it")).not.toBeInTheDocument();
    rerender(
      <EntryAssociations
        entry={entry({ associations: [{ id: "a1", entry_id: "e1", payee_id: "p1", payee_name: "Ana", kind: "gift", amount: null, note: "", moves_balance: false }] })}
        payeeId="p1"
        canEdit={false}
        onChanged={() => {}}
      />,
    );
    expect(screen.queryByRole("button", { name: "Add a meaning" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Remove" })).not.toBeInTheDocument();
  });

  it("reports a refused removal", async () => {
    f05.mockImplementation(() => bad("Try again."));
    render(
      <EntryAssociations
        entry={entry({ associations: [{ id: "a1", entry_id: "e1", payee_id: "p1", payee_name: "Ana", kind: "gift", amount: null, note: "", moves_balance: false }] })}
        payeeId="p1"
        canEdit
        onChanged={() => {}}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Try again.");
  });
});

describe("MergePayee", () => {
  it("finds another person, merges into them and can undo", async () => {
    const merged = vi.fn();
    f05.mockImplementation((method: string, path: string) => {
      if (method === "GET") return ok(page([person(1), person(2, { upi_ids: [{ id: "u", value: "two@bank" }] }), person(3)]));
      if (path.endsWith("/merge")) return ok({ merge_id: "m1" });
      return ok({});
    });
    render(<MergePayee person={person(1)} onMerged={merged} />);
    await userEvent.type(screen.getByLabelText("Name or UPI id to keep"), "two");
    await userEvent.click(screen.getByRole("button", { name: "Find people" }));
    expect(await screen.findByText("Person 2 · two@bank")).toBeInTheDocument();
    expect(screen.queryByText(/^Person 1/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Merge into Person 2" }));
    expect(await screen.findByText(/Merged Person 1 into Person 2/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Undo merge" }));
    expect(await screen.findByText("Merge undone.")).toBeInTheDocument();
    expect(f05).toHaveBeenCalledWith("POST", "/payees/p1/merge", { into_payee_id: "p2" });
    expect(merged).toHaveBeenCalledTimes(2);
  });

  it("says when nobody matches and shows refusals", async () => {
    f05.mockImplementationOnce(() => ok(page([person(1)])));
    render(<MergePayee person={person(1)} onMerged={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Find people" }));
    expect(await screen.findByText("Nobody else matches that.")).toBeInTheDocument();
    f05.mockImplementationOnce(() => bad("We couldn't search."));
    await userEvent.click(screen.getByRole("button", { name: "Find people" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("couldn't search");
  });

  it("reports a refused merge and a refused undo", async () => {
    f05.mockImplementation((method: string, path: string) => {
      if (method === "GET") return ok(page([person(2)]));
      if (path.endsWith("/merge")) return bad("Pick two different payees.");
      return ok({});
    });
    render(<MergePayee person={person(1)} onMerged={() => {}} />);
    await userEvent.click(screen.getByRole("button", { name: "Find people" }));
    await userEvent.click(await screen.findByRole("button", { name: "Merge into Person 2" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Pick two different payees.");
    f05.mockImplementation((method: string, path: string) => {
      if (method === "GET") return ok(page([person(2)]));
      if (path.endsWith("/merge")) return ok({ merge_id: "m1" });
      return bad("Already undone.");
    });
    await userEvent.click(screen.getByRole("button", { name: "Find people" }));
    await userEvent.click(await screen.findByRole("button", { name: "Merge into Person 2" }));
    await userEvent.click(await screen.findByRole("button", { name: "Undo merge" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Already undone.");
  });
});

describe("AccountUpiIds", () => {
  it("lists, adds and removes UPI ids of an account", async () => {
    let ids = [{ id: "u1", value: "mine@bank" }];
    f05.mockImplementation((method: string) => {
      if (method === "GET") return ok({ results: ids });
      if (method === "POST") ids = [...ids, { id: "u2", value: "second@bank" }];
      else ids = [];
      return ok({});
    });
    render(<AccountUpiIds accountId="a1" canEdit />);
    expect(await screen.findByText("mine@bank")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Add a UPI id"), "second@bank");
    await userEvent.click(screen.getByRole("button", { name: "Add UPI id" }));
    expect(await screen.findByText("second@bank")).toBeInTheDocument();
    expect(screen.getByLabelText("Add a UPI id")).toHaveValue("");
    await userEvent.click(screen.getByRole("button", { name: "Remove mine@bank" }));
    expect(await screen.findByText("No UPI id added yet.")).toBeInTheDocument();
  });

  it("explains refusals and is read-only for members", async () => {
    f05.mockImplementation((method: string) => (method === "GET" ? ok({ results: [{ id: "u1", value: "mine@bank" }] }) : bad("Already used.")));
    const { unmount } = render(<AccountUpiIds accountId="a1" canEdit />);
    await screen.findByText("mine@bank");
    await userEvent.type(screen.getByLabelText("Add a UPI id"), "x@bank");
    await userEvent.click(screen.getByRole("button", { name: "Add UPI id" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Already used.");
    await userEvent.click(screen.getByRole("button", { name: "Remove mine@bank" }));
    await waitFor(() => expect(within(screen.getByRole("alert")).getByText("Already used.")).toBeInTheDocument());
    unmount();
    render(<AccountUpiIds accountId="a1" canEdit={false} />);
    await screen.findByText("mine@bank");
    expect(screen.getByText(/Only the household owner/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Remove/ })).not.toBeInTheDocument();
  });

  it("says when the list cannot load", async () => {
    f05.mockImplementation(() => bad("We couldn't load the UPI ids."));
    render(<AccountUpiIds accountId="a1" canEdit />);
    expect(await screen.findByRole("alert")).toHaveTextContent("couldn't load");
  });
});
