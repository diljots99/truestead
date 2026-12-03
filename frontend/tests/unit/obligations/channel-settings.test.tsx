import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";

import { ChannelSettings } from "@/components/obligations/ChannelSettings";
import type { NotificationSettings } from "@/lib/obligations";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const base = {
  availability: "available",
  verified: true,
  address_hint: null,
  include_amounts: false,
  alert_types: [],
  failing: false,
};
const settings: NotificationSettings = {
  quiet_start: "22:00",
  quiet_end: "08:00",
  channels: [
    { ...base, channel: "in_app", enabled: true },
    { ...base, channel: "email", enabled: false, address_hint: "o***@example.test", verified: false },
    { ...base, channel: "whatsapp", availability: "coming_soon", enabled: false },
  ],
};

afterEach(() => vi.restoreAllMocks());

describe("ChannelSettings", () => {
  it("shows quiet hours, coming-soon channels and that in-app is always on", () => {
    render(<ChannelSettings settings={settings} />);
    expect(screen.getByText(/Quiet hours are 22:00 to 08:00/)).toBeInTheDocument();
    expect(screen.getByText("Coming soon.")).toBeInTheDocument();
    expect(screen.getByLabelText("Always on")).toBeDisabled();
    expect(screen.getByText(/not confirmed yet/)).toBeInTheDocument();
  });

  it("turns a channel on and refreshes", async () => {
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => ({}) });
    vi.stubGlobal("fetch", fetchMock);
    render(<ChannelSettings settings={settings} />);
    await userEvent.click(screen.getAllByLabelText("Send reminders here")[0]);
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/me/channels/email");
  });

  it("shows the reason when a change is refused", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, json: async () => ({ detail: "Enter a full email address." }) }),
    );
    render(<ChannelSettings settings={settings} />);
    await userEvent.click(screen.getAllByLabelText("Include amounts and names")[0]);
    expect(await screen.findByText("Enter a full email address.")).toBeInTheDocument();
  });

  it("lists the alert types an enabled channel carries", () => {
    render(
      <ChannelSettings
        settings={{
          ...settings,
          channels: [
            { ...base, channel: "carrier_pigeon", enabled: true, alert_types: ["bill_reminder", "odd_type"] },
          ],
        }}
      />,
    );
    expect(screen.getByText(/odd_type/)).toBeInTheDocument();
    expect(screen.getByRole("heading", { name: "carrier_pigeon" })).toBeInTheDocument();
  });

  it("flags a failing channel, shows a confirmed address, and copes with an unreadable refusal", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({ ok: false, json: async () => Promise.reject(new Error("no body")) }),
    );
    render(
      <ChannelSettings
        settings={{
          ...settings,
          channels: [
            { ...base, channel: "email", enabled: true, failing: true, address_hint: "a***@example.test" },
          ],
        }}
      />,
    );
    expect(screen.getByText("Messages here are not getting through.")).toBeInTheDocument();
    expect(screen.queryByText(/not confirmed yet/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Include amounts and names"));
    expect(await screen.findByText(/Couldn't save that/)).toBeInTheDocument();
  });
});
