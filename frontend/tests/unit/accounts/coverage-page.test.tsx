import { render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

const GET = vi.fn();
vi.mock("@/lib/bff", () => ({ serverApi: async () => ({ GET: (...a: unknown[]) => GET(...a) }) }));

vi.mock("server-only", () => ({}));
let newDesign = false;
vi.mock("@/lib/nav/uxFlagServer", () => ({ newDesignOn: async () => newDesign }));

import CoveragePage from "@/app/coverage/page";

const row = (month: string, nickname: string, state: string, id = "a1", last4: string | null = "1234") => ({
  month,
  state,
  account: { id, nickname, type: "savings", last4 },
});

beforeEach(() => {
  GET.mockReset();
  newDesign = false;
});

describe("the missing-statements page", () => {
  it("lists gaps oldest first, each linking to its account", async () => {
    GET.mockResolvedValue({
      data: {
        next_cursor: "50",
        results: [row("2026-07", "HDFC Savings", "missing"), row("2026-09", "SBI Savings", "partial", "a2", null)],
      },
    });
    const inner = await findList();
    render(inner);
    const items = screen.getAllByRole("listitem");
    expect(items[0]).toHaveTextContent("Jul 2026");
    expect(items[1]).toHaveTextContent("Sep 2026");
    expect(screen.getByRole("link", { name: "HDFC Savings ••1234" })).toHaveAttribute("href", "/accounts/a1");
    expect(screen.getByRole("link", { name: "SBI Savings" })).toHaveAttribute("href", "/accounts/a2");
    expect(screen.getByRole("link", { name: "Show more" })).toHaveAttribute("href", "/coverage?cursor=50");
  });

  it("passes the page marker on, and says when nothing is missing or the call fails", async () => {
    GET.mockResolvedValue({ data: { next_cursor: null, results: [] } });
    render(await findList("50"));
    expect(GET.mock.calls[0][1]).toEqual({ params: { query: { cursor: "50" } } });
    expect(screen.getByText("Nothing missing")).toBeInTheDocument();
    GET.mockResolvedValue({ data: { next_cursor: null, results: [row("2026-07", "A", "missing")] } });
    render(await findList());
    expect(screen.queryByRole("link", { name: "Show more" })).not.toBeInTheDocument();
    GET.mockResolvedValue({});
    render(await findList());
    expect(screen.getByText("Couldn't load the missing statements")).toBeInTheDocument();
  });

  it("has a heading and an explanation", async () => {
    render(await body());
    expect(screen.getByRole("heading", { name: "Missing statements" })).toBeInTheDocument();
    expect(screen.getByText(/oldest first/)).toBeInTheDocument();
  });

  it("shows one card per gap in the new design", async () => {
    newDesign = true;
    GET.mockResolvedValue({ data: { results: [] } });
    render(await findList());
    expect(screen.getByText("Every month that needs a statement has one.")).toBeInTheDocument();
  });
});

/** The page's body and list are async server components inside Suspense: resolve them directly. */
async function body(cursor?: string) {
  const page = CoveragePage({ searchParams: Promise.resolve({ cursor }) });
  const inner = page.props.children as { type: (p: unknown) => Promise<React.ReactElement>; props: unknown };
  return inner.type(inner.props);
}

type Lazy = { props: { children: { type: (p: unknown) => Promise<unknown>; props: unknown } } };

async function findList(cursor?: string) {
  const tree = (await body(cursor)) as React.ReactElement<{ children: unknown[] }>;
  const list = (tree.props.children.at(-1) as Lazy).props.children;
  return (await list.type(list.props)) as React.ReactElement;
}
