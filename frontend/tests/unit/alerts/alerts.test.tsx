import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const f05 = vi.fn();
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));

import { AlertsBadge } from "@/components/alerts/AlertsBadge";
import { AlertsList, type BudgetAlertView } from "@/components/alerts/AlertsList";

const ok = (data: unknown) => Promise.resolve({ ok: true, data });
const bad = (message: string) => Promise.resolve({ ok: false, message });

function alert(n: number, over: Partial<BudgetAlertView> = {}): BudgetAlertView {
  return { id: `a${n}`, threshold: "warn", message: `Message ${n}`, seen: false, created_at: "2026-11-20T10:00:00Z", ...over };
}

beforeEach(() => {
  f05.mockReset();
});

describe("AlertsBadge", () => {
  it("none waiting", () => {
    render(<AlertsBadge budgetAlerts={0} spendingAlerts={0} />);
    expect(screen.getByRole("link", { name: "Alerts: none waiting" })).toHaveAttribute("href", "/alerts");
  });
  it("merges both kinds into one count", () => {
    render(<AlertsBadge budgetAlerts={2} spendingAlerts={3} />);
    expect(screen.getByRole("link", { name: "Alerts: 5 waiting" })).toBeInTheDocument();
    expect(screen.getByText("5")).toBeInTheDocument();
  });
  it("caps a large count", () => {
    render(<AlertsBadge budgetAlerts={100} spendingAlerts={5} />);
    expect(screen.getByText("99+")).toBeInTheDocument();
  });
});

describe("AlertsList", () => {
  it("empty", () => {
    render(<AlertsList initial={[]} />);
    expect(screen.getByText("No budget alerts")).toBeInTheDocument();
  });

  it("shows each alert in words and marks one seen", async () => {
    f05.mockReturnValueOnce(ok(null));
    render(<AlertsList initial={[alert(1), alert(2, { threshold: "over", seen: true }), alert(3, { threshold: "other" })]} />);
    expect(screen.getByText("Close to the limit")).toBeInTheDocument();
    expect(screen.getByText("Over budget")).toBeInTheDocument();
    expect(screen.getByText("other")).toBeInTheDocument();
    expect(screen.getAllByText("20 Nov 2026")).toHaveLength(3);
    expect(screen.getByText("Seen")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Mark seen" })[0]);
    await waitFor(() => expect(screen.getAllByText("Seen")).toHaveLength(2));
    expect(f05).toHaveBeenCalledWith("POST", "/budget-alerts/a1/seen", {});
  });

  it("error: shows why", async () => {
    f05.mockReturnValueOnce(bad("Couldn't save. Try again."));
    render(<AlertsList initial={[alert(1)]} />);
    await userEvent.click(screen.getByRole("button", { name: "Mark seen" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't save");
  });
});

import { LiveAlertsBadge } from "@/components/alerts/LiveAlertsBadge";

describe("LiveAlertsBadge", () => {
  it("counts unseen budget alerts and open spending alerts", async () => {
    f05.mockImplementation((_m: string, path: string) =>
      path === "/budget-alerts"
        ? ok({ results: [{ seen: false }, { seen: true }, { seen: false }] })
        : ok({ results: [{}] }),
    );
    render(<LiveAlertsBadge />);
    expect(await screen.findByRole("link", { name: "Alerts: 3 waiting" })).toBeInTheDocument();
  });

  it("shows none when the lists cannot be loaded", async () => {
    f05.mockImplementation(() => bad("offline"));
    render(<LiveAlertsBadge />);
    await waitFor(() => expect(f05).toHaveBeenCalledTimes(2));
    expect(screen.getByRole("link", { name: "Alerts: none waiting" })).toBeInTheDocument();
  });

  it("ignores an answer that arrives after it was removed", async () => {
    const release: ((v: unknown) => void)[] = [];
    f05.mockImplementation(() => new Promise((r) => release.push(r)));
    const { unmount } = render(<LiveAlertsBadge />);
    unmount();
    for (const r of release) r({ ok: true, data: { results: [] } });
    await Promise.resolve();
  });
});
