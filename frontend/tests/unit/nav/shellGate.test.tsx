import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

vi.mock("next/navigation", () => ({ usePathname: () => "/", useRouter: () => ({ push: vi.fn() }) }));
vi.mock("@/components/alerts/LiveAlertsBadge", () => ({ LiveAlertsBadge: () => null }));
vi.mock("@/components/shell/useReviewCount", () => ({ useReviewCount: () => 3 }));
vi.mock("@/components/layout/ThemeToggle", () => ({ ThemeToggle: () => null }));
vi.mock("@/components/layout/DensityToggle", () => ({ DensityToggle: () => null }));

import { ShellGate } from "@/components/layout/ShellGate";
import { isUxFlagOn } from "@/lib/nav";

describe("design switch", () => {
  it("is on without the cookie and off only when it says old", () => {
    expect(isUxFlagOn(undefined)).toBe(true);
    expect(isUxFlagOn("new")).toBe(true);
    expect(isUxFlagOn("old")).toBe(false);
  });
  it("shows the old sidebar when off and the 12 places when on", () => {
    const { unmount } = render(<ShellGate>x</ShellGate>);
    expect(screen.getByText("Overview")).toBeTruthy();
    unmount();
    render(<ShellGate newDesign>x</ShellGate>);
    expect(screen.queryByRole("heading", { name: "Overview" })).toBeNull();
    expect(screen.getAllByText("Accounts and debts").length).toBeGreaterThan(0);
  });
});
