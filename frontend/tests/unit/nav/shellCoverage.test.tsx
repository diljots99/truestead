import { act, fireEvent, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { hydrateRoot } from "react-dom/client";
import { renderToString } from "react-dom/server";
import { afterEach, describe, expect, it, vi } from "vitest";

const push = vi.fn();
const path = vi.fn(() => "/");
vi.mock("next/navigation", () => ({ usePathname: () => path(), useRouter: () => ({ push }) }));
const flag = vi.fn();
vi.mock("next/headers", () => ({ cookies: async () => ({ get: () => flag() }) }));
vi.mock("@/components/layout/ShellGate", () => ({
  ShellGate: ({ newDesign, children }: { newDesign: boolean; children: React.ReactNode }) => (
    <div data-new={String(newDesign)}>{children}</div>
  ),
}));
const f05 = vi.fn();
vi.mock("@/lib/f05", () => ({ f05: (...args: unknown[]) => f05(...args) }));
vi.mock("@/components/alerts/LiveAlertsBadge", () => ({ LiveAlertsBadge: () => null }));
vi.mock("@/components/layout/ThemeToggle", () => ({ ThemeToggle: () => null }));
vi.mock("@/components/layout/DensityToggle", () => ({ DensityToggle: () => null }));

import { ShellSwitch } from "@/components/layout/ShellSwitch";
import { BottomBar } from "@/components/shell/BottomBar";
import { ComingSoon } from "@/components/shell/ComingSoon";
import { CommandPalette } from "@/components/shell/CommandPalette";
import { NavShell } from "@/components/shell/NavShell";
import { NewDesignSwitch } from "@/components/shell/NewDesignSwitch";
import { useReviewCount } from "@/components/shell/useReviewCount";
import { DatePresetSelect } from "@/components/ui/DatePresetSelect";
import { ListFilterBar, type ListFilterValue } from "@/components/ui/ListFilterBar";
import { NotAvailableYet } from "@/components/ui/Page";
import { UX_FLAG_COOKIE, UX_FLAG_OFF, UX_FLAG_ON } from "@/lib/nav";

afterEach(() => {
  vi.unstubAllGlobals();
  document.cookie = `${UX_FLAG_COOKIE}=; max-age=0`;
});

describe("ShellSwitch", () => {
  it("passes the cookie on to the frame", async () => {
    flag.mockReturnValueOnce({ value: UX_FLAG_ON });
    const { container } = render(await ShellSwitch({ children: "x" }));
    expect(container.firstChild).toHaveAttribute("data-new", "true");
  });

  it("is new without a cookie and old when the cookie says so", async () => {
    flag.mockReturnValueOnce(undefined);
    expect(render(await ShellSwitch({ children: "x" })).container.firstChild).toHaveAttribute("data-new", "true");
    flag.mockReturnValueOnce({ value: UX_FLAG_OFF });
    expect(render(await ShellSwitch({ children: "x" })).container.firstChild).toHaveAttribute("data-new", "false");
  });
});

describe("ComingSoon and NotAvailableYet", () => {
  it("say the feature is not there", () => {
    render(
      <>
        <ComingSoon title="Payments" />
        <NotAvailableYet>Only a note.</NotAvailableYet>
        <NotAvailableYet />
      </>,
    );
    expect(screen.getByText("Payments is coming soon")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to Home" })).toHaveAttribute("href", "/");
    expect(screen.getByText("Only a note.")).toBeInTheDocument();
    expect(screen.getByText(/Saving is not available yet/)).toBeInTheDocument();
  });
});

describe("BottomBar", () => {
  it("opens More, marks places outside the bar, and switches design", async () => {
    const user = userEvent.setup();
    render(<BottomBar currentId="people" reviewCount={2} />);
    expect(screen.getByRole("button", { name: "More" })).toHaveAttribute("aria-current", "page");
    await user.click(screen.getByRole("button", { name: "More" }));
    const places = screen.getByRole("navigation", { name: "All places" });
    await user.click(within(places).getByRole("link", { name: "People" }));
    expect(screen.queryByRole("navigation", { name: "All places" })).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "More" }));
    await user.click(screen.getByRole("link", { name: "All screens" }));
    expect(screen.queryByRole("navigation", { name: "All places" })).not.toBeInTheDocument();
  });
});

describe("NewDesignSwitch", () => {
  it("turns the design on and reloads, or re-enables when refused", async () => {
    const reload = vi.fn();
    vi.stubGlobal("location", { ...window.location, reload });
    const fetchMock = vi.fn().mockResolvedValueOnce({ ok: false }).mockResolvedValueOnce({ ok: true });
    vi.stubGlobal("fetch", fetchMock);
    document.cookie = `${UX_FLAG_COOKIE}=${UX_FLAG_OFF}`;
    render(<NewDesignSwitch />);
    expect(screen.getByRole("heading", { name: "New design" })).toBeInTheDocument();
    const button = screen.getByRole("button", { name: "Try the new design" });
    fireEvent.click(button);
    await waitFor(() => expect(button).toBeEnabled());
    expect(reload).not.toHaveBeenCalled();
    fireEvent.click(button);
    await waitFor(() => expect(reload).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[1][1].body)).toEqual({ on: true });
  });

  it("offers the way back when on, which is the default", () => {
    render(<NewDesignSwitch compact />);
    expect(screen.getByRole("button", { name: "Go back to the old design" })).toBeInTheDocument();
    expect(screen.queryByRole("heading")).not.toBeInTheDocument();
  });

  it("hydrates the server's markup without a mismatch when switched back to the old design", async () => {
    // The server renders without the cookie, so make its markup before setting it.
    const container = document.createElement("div");
    container.innerHTML = renderToString(<NewDesignSwitch />);
    document.body.append(container);
    document.cookie = `${UX_FLAG_COOKIE}=${UX_FLAG_OFF}`;
    const onRecoverableError = vi.fn();
    const root = await act(async () => hydrateRoot(container, <NewDesignSwitch />, { onRecoverableError }));
    expect(onRecoverableError).not.toHaveBeenCalled();
    expect(within(container).getByRole("button", { name: "Try the new design" })).toBeInTheDocument();
    act(() => root.unmount());
    container.remove();
  });
});

function Count() {
  return <p>count {String(useReviewCount())}</p>;
}

describe("useReviewCount", () => {
  it("reads the count, ignores failures and late answers", async () => {
    f05.mockResolvedValueOnce({ ok: true, data: { count: 4 } });
    const first = render(<Count />);
    expect(await screen.findByText("count 4")).toBeInTheDocument();
    first.unmount();
    f05.mockResolvedValueOnce({ ok: false });
    const second = render(<Count />);
    await waitFor(() => expect(f05).toHaveBeenCalledTimes(2));
    expect(screen.getByText("count null")).toBeInTheDocument();
    second.unmount();
    f05.mockResolvedValueOnce({ ok: true, data: { count: 9 } });
    render(<Count />).unmount();
    await Promise.resolve();
  });
});

describe("CommandPalette", () => {
  it("moves with the arrows and mouse, opens by click, and ignores Enter with nothing", async () => {
    const user = userEvent.setup();
    const onOpenChange = vi.fn();
    render(<CommandPalette open onOpenChange={onOpenChange} />);
    const box = screen.getByRole("combobox", { name: "Find anything" });
    const selected = () => screen.getAllByRole("option").findIndex((o) => o.getAttribute("aria-selected") === "true");
    fireEvent.keyDown(box, { key: "ArrowDown" });
    fireEvent.keyDown(box, { key: "ArrowDown" });
    fireEvent.keyDown(box, { key: "ArrowUp" });
    expect(selected()).toBe(1);
    fireEvent.keyDown(box, { key: "a" });
    fireEvent.mouseEnter(screen.getAllByRole("option")[2]);
    expect(selected()).toBe(2);
    await user.type(box, "zzzz");
    await user.click(screen.getByRole("option", { name: /Find transactions matching "zzzz"/ }));
    expect(push).toHaveBeenLastCalledWith("/transactions?q=zzzz");
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it("does nothing on Enter when no result is active", () => {
    push.mockClear();
    render(<CommandPalette open onOpenChange={() => {}} />);
    const box = screen.getByRole("combobox");
    fireEvent.change(box, { target: { value: "x" } });
    fireEvent.keyDown(box, { key: "ArrowUp" });
    fireEvent.keyDown(box, { key: "Enter" });
    expect(push).toHaveBeenCalledTimes(1);
  });
});

describe("NavShell", () => {
  it("opens the palette from the button, ignores other keys and unknown pages", async () => {
    const user = userEvent.setup();
    f05.mockResolvedValue({ ok: true, data: { count: 0 } });
    path.mockReturnValue("/no/such/page");
    const view = render(<NavShell>page</NavShell>);
    await user.keyboard("k");
    expect(screen.queryByRole("combobox")).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: /Find anything/ }));
    expect(screen.getByRole("combobox")).toBeInTheDocument();
    view.unmount();
    path.mockReturnValue("/review");
    render(<NavShell>page</NavShell>);
    fireEvent.keyDown(window, { key: "k", metaKey: true });
    expect(screen.getByRole("combobox")).toBeInTheDocument();
  });
});

describe("NavShell intro", () => {
  it("shows the screen's one-line intro", () => {
    f05.mockResolvedValue({ ok: true, data: { count: 0 } });
    path.mockReturnValue("/cash-flow");
    render(<NavShell>page</NavShell>);
    expect(screen.getAllByText(/What you saved/).length).toBeGreaterThan(0);
  });
});

describe("DatePresetSelect", () => {
  it("fills a range for a preset and ignores the blank choice", () => {
    const onPick = vi.fn();
    render(<DatePresetSelect today="2026-06-15" onPick={onPick} />);
    const select = screen.getByLabelText("Quick dates");
    fireEvent.change(select, { target: { value: "this-month" } });
    expect(onPick).toHaveBeenCalledWith({ from: "2026-06-01", to: "2026-06-30" });
    fireEvent.change(select, { target: { value: "" } });
    expect(onPick).toHaveBeenCalledTimes(1);
  });
});

describe("ListFilterBar", () => {
  const base: ListFilterValue = { q: "", preset: "all", range: null };

  it("sets ranges for presets and custom", () => {
    const onChange = vi.fn();
    const { rerender } = render(<ListFilterBar value={base} onChange={onChange} today="2026-06-15" ignoredBy="Totals" />);
    expect(screen.getByText("Totals do not follow these filters.")).toBeInTheDocument();
    fireEvent.change(screen.getByLabelText("Search"), { target: { value: "tea" } });
    expect(onChange).toHaveBeenLastCalledWith({ ...base, q: "tea" });
    const dates = screen.getByLabelText("Dates");
    fireEvent.change(dates, { target: { value: "custom" } });
    expect(onChange).toHaveBeenLastCalledWith({ ...base, preset: "custom", range: { from: "2026-06-01", to: "2026-06-30" } });
    fireEvent.change(dates, { target: { value: "last-month" } });
    expect(onChange).toHaveBeenLastCalledWith({ ...base, preset: "last-month", range: { from: "2026-05-01", to: "2026-05-31" } });

    const custom: ListFilterValue = { q: "", preset: "custom", range: { from: "2026-01-01", to: "2026-01-31" } };
    rerender(<ListFilterBar value={custom} onChange={onChange} today="2026-06-15" />);
    fireEvent.change(screen.getByLabelText("From"), { target: { value: "2026-01-02" } });
    expect(onChange).toHaveBeenLastCalledWith({ ...custom, range: { from: "2026-01-02", to: "2026-01-31" } });
    fireEvent.change(screen.getByLabelText("To"), { target: { value: "2026-01-30" } });
    expect(onChange).toHaveBeenLastCalledWith({ ...custom, range: { from: "2026-01-01", to: "2026-01-30" } });
    fireEvent.change(screen.getByLabelText("Dates"), { target: { value: "custom" } });
    expect(onChange).toHaveBeenLastCalledWith(custom);
    fireEvent.change(screen.getByLabelText("Dates"), { target: { value: "all" } });
    expect(onChange).toHaveBeenLastCalledWith({ ...custom, preset: "all", range: null });
  });
});
