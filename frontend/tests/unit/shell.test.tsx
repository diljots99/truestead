import { fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AppShell } from "@/components/layout/AppShell";
import { serverSnapshot, ThemeToggle } from "@/components/layout/ThemeToggle";
import { csrfToken, newIdempotencyKey } from "@/lib/api/client";

function mockScheme(dark: boolean) {
  window.matchMedia = vi.fn().mockReturnValue({
    matches: dark,
    addEventListener: vi.fn(),
    removeEventListener: vi.fn(),
  }) as unknown as typeof window.matchMedia;
}

describe("ThemeToggle", () => {
  beforeEach(() => {
    delete document.documentElement.dataset.theme;
    localStorage.clear();
  });
  afterEach(() => vi.restoreAllMocks());

  it("follows the OS, then stores the user's choice", () => {
    mockScheme(true);
    const { unmount } = render(<ThemeToggle />);
    const button = screen.getByRole("button", { name: "Switch to light theme" });
    fireEvent.click(button);
    expect(document.documentElement.dataset.theme).toBe("light");
    expect(localStorage.getItem("ts-theme")).toBe("light");
    expect(screen.getByRole("button", { name: "Switch to dark theme" })).toBeInTheDocument();
    unmount();
  });

  it("starts from a saved theme and survives unavailable storage", () => {
    document.documentElement.dataset.theme = "light";
    mockScheme(true);
    vi.spyOn(Storage.prototype, "setItem").mockImplementation(() => {
      throw new Error("blocked");
    });
    render(<ThemeToggle />);
    fireEvent.click(screen.getByRole("button", { name: "Switch to dark theme" }));
    expect(document.documentElement.dataset.theme).toBe("dark");
  });
});

describe("serverSnapshot", () => {
  it("renders light on the server", () => {
    expect(serverSnapshot()).toBe(false);
  });
});

describe("AppShell", () => {
  it("has a skip link, main navigation and the maker credit", () => {
    mockScheme(false);
    render(
      <AppShell>
        <p>Body</p>
      </AppShell>,
    );
    expect(screen.getByRole("link", { name: "Skip to content" })).toHaveAttribute("href", "#content");
    expect(screen.getByRole("navigation", { name: "Main" })).toBeInTheDocument();
    expect(screen.getByText("Truestead by Diljot Singh · Open source (MIT)")).toBeInTheDocument();
  });
});

describe("api client helpers", () => {
  it("creates unique idempotency keys", () => {
    expect(newIdempotencyKey()).not.toBe(newIdempotencyKey());
  });
  it("reads the CSRF cookie", () => {
    expect(csrfToken("a=1; csrftoken=abc%3D; b=2")).toBe("abc=");
    expect(csrfToken("a=1")).toBe("");
    document.cookie = "csrftoken=fromdoc";
    expect(csrfToken()).toBe("fromdoc");
  });
  it("has no CSRF token on the server", () => {
    vi.stubGlobal("document", undefined);
    try {
      expect(csrfToken()).toBe("");
    } finally {
      vi.unstubAllGlobals();
    }
  });
});

describe("AppShell navigation groups", () => {
  it("groups links under headings and keeps settings collapsed", () => {
    mockScheme(false);
    render(
      <AppShell>
        <p>Body</p>
      </AppShell>,
    );
    for (const name of ["Overview", "Money", "Bills and dues", "Plan ahead", "Own and protect", "Day to day", "Records and reports"]) {
      expect(screen.getByRole("heading", { name })).toBeInTheDocument();
    }
    expect(screen.getByText("Settings").closest("details")).not.toHaveAttribute("open");
    expect(screen.getByRole("link", { name: "Net worth" })).toHaveAttribute("href", "/net-worth");
  });
});
