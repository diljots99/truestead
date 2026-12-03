import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const f05 = vi.fn();
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));

import { AiProviderCard } from "@/components/settings/AiProviderCard";

const ok = (data: unknown) => Promise.resolve({ ok: true, data });
const bad = (message: string) => Promise.resolve({ ok: false, message });
const OFF = { enabled: false, provider: null, daily_group_cap: 200 };
const ON = { enabled: true, provider: "anthropic", daily_group_cap: 50 };

beforeEach(() => {
  f05.mockReset();
});

describe("AiProviderCard states", () => {
  it("default (off): explains your key, your data, and has no revoke", () => {
    render(<AiProviderCard initial={OFF} />);
    expect(screen.getByText(/Your key, your data/)).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Off");
    expect(screen.queryByRole("button", { name: "Revoke key" })).toBeNull();
    expect(screen.getByRole("button", { name: "Turn on" })).toBeDisabled();
  });

  it("on: says which provider and the daily limit, offers replace and revoke", () => {
    render(<AiProviderCard initial={ON} />);
    expect(screen.getByRole("status")).toHaveTextContent("On with anthropic. Up to 50 payees a day.");
    expect(screen.getByRole("button", { name: "Replace key" })).toBeInTheDocument();
  });

  it("the key field is write-only: hidden while typing, cleared once saved, never shown again", async () => {
    f05.mockReturnValueOnce(ok(ON));
    render(<AiProviderCard initial={OFF} />);
    const field = screen.getByLabelText("API key");
    expect(field).toHaveAttribute("type", "password");
    await userEvent.type(field, "sk-secret-0123456789");
    await userEvent.clear(screen.getByLabelText("Payees to ask about each day"));
    await userEvent.type(screen.getByLabelText("Payees to ask about each day"), "50");
    await userEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByText(/On with anthropic/)).toBeInTheDocument();
    expect(f05).toHaveBeenCalledWith(
      "PUT",
      "/categorisation/ai-provider",
      { provider: "anthropic", api_key: "sk-secret-0123456789", daily_group_cap: 50 },
      expect.any(String),
    );
    expect(screen.getByLabelText("API key")).toHaveValue("");
    expect(document.body.textContent).not.toContain("sk-secret");
  });

  it("revoking turns it off", async () => {
    f05.mockReturnValueOnce(ok(null));
    render(<AiProviderCard initial={ON} />);
    await userEvent.click(screen.getByRole("button", { name: "Revoke key" }));
    expect(await screen.findByText("Off")).toBeInTheDocument();
    expect(f05).toHaveBeenCalledWith("DELETE", "/categorisation/ai-provider");
  });

  it("error: shows why and still clears the typed key", async () => {
    f05.mockReturnValueOnce(bad("Please confirm it's you."));
    render(<AiProviderCard initial={OFF} />);
    await userEvent.type(screen.getByLabelText("API key"), "sk-secret-0123456789");
    await userEvent.click(screen.getByRole("button", { name: "Turn on" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Please confirm it's you.");
    expect(screen.getByLabelText("API key")).toHaveValue("");
    f05.mockReturnValueOnce(bad("Couldn't revoke."));
  });

  it("error on revoke is shown", async () => {
    f05.mockReturnValueOnce(bad("Couldn't revoke."));
    render(<AiProviderCard initial={ON} />);
    await userEvent.click(screen.getByRole("button", { name: "Revoke key" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't revoke.");
  });
});
