import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

const push = vi.fn();
const path = "/accounts/abc";
vi.mock("next/navigation", () => ({ usePathname: () => path, useRouter: () => ({ push }) }));
vi.mock("@/components/alerts/LiveAlertsBadge", () => ({ LiveAlertsBadge: () => null }));
vi.mock("@/components/shell/useReviewCount", () => ({ useReviewCount: () => 3 }));
vi.mock("@/components/layout/ThemeToggle", () => ({ ThemeToggle: () => null }));
vi.mock("@/components/layout/DensityToggle", () => ({ DensityToggle: () => null }));

import { NavShell } from "@/components/shell/NavShell";

describe("NavShell", () => {
  it("marks the current place", () => {
    render(<NavShell>page</NavShell>);
    const main = screen.getByRole("navigation", { name: "Main" });
    const current = main.querySelector('[aria-current="page"]');
    expect(current?.textContent).toContain("Accounts and debts");
    expect(main.querySelectorAll("li")).toHaveLength(12);
  });
  it("has the phone bottom bar with More", () => {
    render(<NavShell>page</NavShell>);
    expect(screen.getByRole("button", { name: "More" })).toBeTruthy();
  });
  it("opens find anything with Ctrl+K and opens a page by keyboard", async () => {
    const user = userEvent.setup();
    render(<NavShell>page</NavShell>);
    await user.keyboard("{Control>}k{/Control}");
    await user.keyboard("net worth");
    await user.keyboard("{Enter}");
    expect(push).toHaveBeenCalledWith("/net-worth");
  });
});

describe("review count", () => {
  it("shows how many lines wait in To review", () => {
    render(<NavShell>page</NavShell>);
    expect(screen.getAllByText(/to review/).length).toBeGreaterThan(0);
  });
});
