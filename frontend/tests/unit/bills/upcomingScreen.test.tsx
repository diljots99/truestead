import { render, screen } from "@testing-library/react";
import { isValidElement, type ReactElement, type ReactNode, Suspense } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { UpcomingScreen } from "@/components/obligations/UpcomingScreen";

const state = vi.hoisted(() => ({ flag: undefined as string | undefined }));
const api = vi.hoisted(() => ({
  obligationsGet: vi.fn(),
  obligationsGetAll: vi.fn(),
  householdPeople: vi.fn(async () => []),
}));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh: vi.fn(), push: vi.fn() }) }));
vi.mock("next/headers", () => ({
  cookies: async () => ({ get: () => (state.flag ? { value: state.flag } : undefined) }),
}));
vi.mock("@/lib/obligationsApi", () => api);
vi.mock("@/lib/dates", async (load) => ({ ...(await load<object>()), householdToday: () => "2026-12-16" }));
vi.mock("@/lib/nav/uxFlag", () => ({ UX_FLAG_COOKIE: "ux", isUxFlagOn: (v?: string) => v === "on" }));

/** Runs the async server components so the result can be rendered in jsdom. */
async function resolve(node: ReactNode): Promise<ReactNode> {
  if (Array.isArray(node)) return Promise.all(node.map(resolve));
  if (!isValidElement(node)) return node;
  const el = node as ReactElement<{ children?: ReactNode }>;
  if (typeof el.type === "function" && el.type.constructor.name === "AsyncFunction") {
    return resolve(await (el.type as (p: object) => Promise<ReactNode>)(el.props));
  }
  if (el.type === Suspense) return resolve(el.props.children);
  if (el.type === "div") return <div key={el.key}>{await resolve(el.props.children)}</div>;
  return el;
}
const show = async (tab?: "due" | "paid" | "all", horizon_days?: string) =>
  render(<>{await resolve(UpcomingScreen({ searchParams: Promise.resolve({ horizon_days }), show: tab }))}</>);

const inr = (amount: string) => ({ amount, currency: "INR" });
const item = (id: string, payee_label: string, status: string) => ({
  id,
  obligation_id: `b-${id}`,
  payee_label,
  kind: "bill",
  due_date: "2026-12-20",
  amount: inr("100.00"),
  recent_range: null,
  status,
  days_overdue: 0,
  remainder: inr("100.00"),
  paying_account_label: null,
  above_mandate_limit: false,
});
const list = (items: object[], unknown = 0) => ({
  items,
  known_total: inr("100.00"),
  unknown_amount_count: unknown,
  next_cursor: null,
});

beforeEach(() => {
  state.flag = undefined;
  api.obligationsGet.mockReset();
  api.obligationsGetAll.mockReset();
});

describe("UpcomingScreen, old design", () => {
  it("shows the chosen horizon, with no amount bills counted", async () => {
    api.obligationsGet.mockResolvedValue(list([item("1", "Water", "expected")], 1));
    await show(undefined, "7");
    expect(screen.getByRole("heading", { name: "Coming up" })).toBeInTheDocument();
    expect(screen.getByText(/plus 1 bill with no amount yet/)).toBeInTheDocument();
    expect(api.obligationsGet).toHaveBeenCalledWith("/upcoming", { horizon_days: "7" });
  });

  it("adds paid bills once on the all tab and defaults an odd horizon to 30", async () => {
    api.obligationsGet
      .mockResolvedValueOnce(list([item("1", "Water", "expected")], 2))
      .mockResolvedValueOnce(list([item("1", "Water", "expected"), item("2", "Gas", "paid")]));
    await show("all", "5");
    expect(screen.getByText(/plus 2 bills with no amount yet/)).toBeInTheDocument();
    expect(screen.getAllByText("Water")).toHaveLength(1);
    expect(screen.getByText("Gas")).toBeInTheDocument();
    expect(api.obligationsGet).toHaveBeenLastCalledWith("/upcoming", { horizon_days: "30", status: "paid" });
  });

  it("says nothing about missing amounts when every bill has one", async () => {
    api.obligationsGet.mockResolvedValue(list([item("1", "Water", "expected")]));
    await show();
    expect(screen.queryByText(/no amount yet/)).toBeNull();
  });

  it("asks for paid bills only, and says when loading fails", async () => {
    api.obligationsGet.mockResolvedValue(null);
    await show("paid");
    expect(screen.getByText("Couldn't load what is coming up")).toBeInTheDocument();
    expect(api.obligationsGet).toHaveBeenCalledWith("/upcoming", { horizon_days: "30", status: "paid" });
  });
});

describe("UpcomingScreen, new design", () => {
  beforeEach(() => {
    state.flag = "on";
  });
  const obligations = [
    { id: "b-1", property_label: "Lake View", owned_by_other_feature: false },
    { id: "b-2", property_label: null, owned_by_other_feature: true },
  ];
  const answer = (items: object[]) => (path: string) => Promise.resolve(path === "/obligations" ? obligations : items);

  it("leaves settled bills off the to-pay tab", async () => {
    api.obligationsGetAll.mockImplementation(
      answer([item("1", "Water", "expected"), item("2", "Gas", "paid"), item("3", "Phone", "expected")]),
    );
    await show();
    expect(screen.getByRole("heading", { name: "Bills to pay" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Water" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Phone" })).toBeInTheDocument();
    expect(screen.queryByRole("link", { name: "Gas" })).toBeNull();
  });

  it.each([
    ["paid", "Paid bills", 2],
    ["all", "All bills", 6],
  ] as const)("loads every status for the %s tab", async (tab, title, calls) => {
    api.obligationsGetAll.mockImplementation(answer([item("2", "Gas", "paid")]));
    await show(tab);
    expect(screen.getByRole("heading", { name: title })).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "Gas" })).toHaveLength(1);
    expect(api.obligationsGetAll).toHaveBeenCalledTimes(calls + 1);
  });

  it.each(["/obligations", "/upcoming"])("says when %s does not load", async (broken) => {
    api.obligationsGetAll.mockImplementation((path: string) => Promise.resolve(path === broken ? null : []));
    await show();
    expect(screen.getByText("Couldn't load what is coming up")).toBeInTheDocument();
  });
});
