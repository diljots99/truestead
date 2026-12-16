import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const f05 = vi.fn();
vi.mock("@/lib/f05", async (original) => ({
  ...(await original<typeof import("@/lib/f05")>()),
  f05: (...args: unknown[]) => f05(...args),
}));

import { CategorisationForm } from "@/components/settings/CategorisationForm";

const ok = (data: unknown = null) => Promise.resolve({ ok: true, data });
const bad = (message: string) => Promise.resolve({ ok: false, message });
const OFF = { enabled: false, provider: null, daily_group_cap: 200 };
const ON = { enabled: true, provider: "anthropic", daily_group_cap: 50 };

const ai = () => screen.getByRole("checkbox", { name: "AI category suggestions" });
const starter = () => screen.getByRole("checkbox", { name: "Use starter rules" });
const cap = () => screen.getByRole("spinbutton", { name: "Payees to ask about each day" });
const save = () => userEvent.click(screen.getByRole("button", { name: "Save" }));

beforeEach(() => {
  f05.mockReset();
});

describe("CategorisationForm", () => {
  it("shows the stored values with no key box while suggestions are off", () => {
    render(<CategorisationForm ai={OFF} starterRulesOn />);
    expect(ai()).not.toBeChecked();
    expect(starter()).toBeChecked();
    expect(cap()).toHaveValue(200);
    expect(cap()).toBeDisabled();
    expect(screen.queryByLabelText("API key")).toBeNull();
  });

  it("sends nothing when nothing changed", async () => {
    render(<CategorisationForm ai={ON} starterRulesOn />);
    await save();
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(f05).not.toHaveBeenCalled();
  });

  it("saves the starter rules switch on its own", async () => {
    f05.mockReturnValue(ok());
    render(<CategorisationForm ai={OFF} starterRulesOn />);
    await userEvent.click(starter());
    await save();
    expect(f05).toHaveBeenCalledExactlyOnceWith("PUT", "/categorisation/settings", { starter_rules_enabled: false });
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
  });

  it("needs a key to turn suggestions on, then saves it with the daily number", async () => {
    f05.mockReturnValue(ok(ON));
    render(<CategorisationForm ai={OFF} starterRulesOn />);
    await userEvent.click(ai());
    await save();
    expect(screen.getByText("Enter your API key to turn suggestions on.")).toBeInTheDocument();
    expect(f05).not.toHaveBeenCalled();
    await userEvent.clear(cap());
    await userEvent.type(cap(), "5");
    await userEvent.type(screen.getByLabelText("API key"), "test-key-123");
    await save();
    await waitFor(() => expect(screen.getByLabelText("API key")).toHaveValue(""));
    expect(f05.mock.calls[0].slice(0, 3)).toEqual([
      "PUT",
      "/categorisation/ai-provider",
      { provider: "anthropic", api_key: "test-key-123", daily_group_cap: 5 },
    ]);
  });

  it("asks for the key again to change the daily number, and refuses a number out of range", async () => {
    render(<CategorisationForm ai={ON} starterRulesOn />);
    await userEvent.clear(cap());
    await userEvent.type(cap(), "0");
    await save();
    expect(screen.getByText(/whole number from 1 to 2000/)).toBeInTheDocument();
    await userEvent.clear(cap());
    await userEvent.type(cap(), "10");
    await save();
    expect(screen.getByText(/Enter your API key again/)).toBeInTheDocument();
    expect(f05).not.toHaveBeenCalled();
  });

  it("shows why the key was not saved and clears the box", async () => {
    f05.mockReturnValue(bad("That key looks wrong."));
    render(<CategorisationForm ai={ON} starterRulesOn />);
    await userEvent.type(screen.getByLabelText("API key"), "test-key-123");
    await save();
    expect(await screen.findByText("That key looks wrong.")).toBeInTheDocument();
    expect(screen.getByLabelText("API key")).toHaveValue("");
  });

  it("deletes the key when suggestions are turned off, and says when that fails", async () => {
    f05.mockReturnValueOnce(bad("Couldn't revoke.")).mockReturnValueOnce(ok());
    render(<CategorisationForm ai={ON} starterRulesOn />);
    await userEvent.click(ai());
    await save();
    expect(await screen.findByText("Couldn't revoke.")).toBeInTheDocument();
    await save();
    expect(await screen.findByText("Saved.")).toBeInTheDocument();
    expect(f05).toHaveBeenLastCalledWith("DELETE", "/categorisation/ai-provider");
    await save();
    expect(f05).toHaveBeenCalledTimes(2);
  });

  it("stops before the key when the starter rules cannot be saved", async () => {
    f05.mockReturnValue(bad("Only the owner can do this."));
    render(<CategorisationForm ai={ON} starterRulesOn />);
    await userEvent.click(starter());
    await userEvent.click(ai());
    await save();
    expect(await screen.findByText("Only the owner can do this.")).toBeInTheDocument();
    expect(f05).toHaveBeenCalledTimes(1);
  });
});
