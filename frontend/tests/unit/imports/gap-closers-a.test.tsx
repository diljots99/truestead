import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AiReadingSettings } from "@/components/imports/AiReadingSettings";
import { ColumnMapper } from "@/components/imports/ColumnMapper";
import { ConnectorConsent } from "@/components/imports/ConnectorConsent";
import { GateResultPanel } from "@/components/imports/GateResultPanel";
import { ImportActions } from "@/components/imports/ImportActions";
import { ImportStatusBadge } from "@/components/imports/ImportStatusBadge";
import { MailboxSettings } from "@/components/imports/MailboxSettings";
import { monthOf } from "@/lib/imports";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const fetchMock = vi.fn();
const reply = (status: number, body: object = {}) =>
  Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) });
beforeEach(() => {
  fetchMock.mockReset();
  refresh.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const lastBody = () => JSON.parse(fetchMock.mock.calls.at(-1)![1].body);

describe("small words", () => {
  it("names the month and the status, with a fallback for an unknown one", () => {
    expect(monthOf(new Date(2026, 0, 5))).toBe("2026-01");
    render(<ImportStatusBadge state="mystery" />);
    expect(screen.getByText("mystery")).toBeInTheDocument();
  });

  it("says where a failed balance check breaks, with or without a line and a note", () => {
    const base = {
      status: "fail",
      expected: { amount: "10", currency: "INR" },
      found: { amount: "9", currency: "INR" },
    };
    const { rerender } = render(
      <GateResultPanel gate={{ ...base, break_ordinal: 3, note: "Check page two" } as never} />,
    );
    expect(screen.getByText(/breaks at line 3/)).toBeInTheDocument();
    expect(screen.getByText("Check page two.")).toBeInTheDocument();
    rerender(<GateResultPanel gate={base as never} />);
    expect(screen.queryByText(/breaks at line/)).toBeNull();
    rerender(<GateResultPanel gate={{ status: "pass", check: "other" } as never} />);
    expect(screen.getByText(/match the statement's own balances/)).toBeInTheDocument();
    rerender(<GateResultPanel gate={{ status: "pass" } as never} />);
    expect(screen.getByText("Adds up.")).toBeInTheDocument();
  });
});

describe("import actions", () => {
  it("posts, refreshes and shows a refusal", async () => {
    fetchMock.mockReturnValueOnce(reply(200)).mockReturnValueOnce(reply(409, { detail: "Not now" }));
    render(<ImportActions importId="i1" state="ready" />);
    await userEvent.click(screen.getByRole("button", { name: "Post this statement" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    await userEvent.click(screen.getByRole("button", { name: "Post this statement" }));
    expect(await screen.findByText("Not now")).toBeInTheDocument();
  });

  it("falls back to a plain refusal, and undoes only with a reason", async () => {
    fetchMock.mockReturnValueOnce(reply(500));
    const { rerender } = render(<ImportActions importId="i1" state="needs_review" />);
    await userEvent.click(screen.getByRole("button", { name: "Read this file again" }));
    expect(await screen.findByText(/Nothing was changed/)).toBeInTheDocument();
    rerender(<ImportActions importId="i1" state="posted" />);
    vi.stubGlobal(
      "prompt",
      vi.fn(() => "  "),
    );
    await userEvent.click(screen.getByRole("button", { name: "Undo this import" }));
    expect(fetchMock).toHaveBeenCalledTimes(1);
    vi.stubGlobal(
      "prompt",
      vi.fn(() => "wrong file"),
    );
    fetchMock.mockReturnValueOnce(reply(200));
    await userEvent.click(screen.getByRole("button", { name: "Undo this import" }));
    await waitFor(() => expect(lastBody()).toEqual({ reason: "wrong file" }));
  });
});

describe("column mapper with declared balances", () => {
  it("sends the opening and closing balances when given", async () => {
    fetchMock.mockReturnValueOnce(reply(200));
    render(<ColumnMapper importId="i1" header={["D", "N"]} rows={[["1", "x"]]} />);
    await userEvent.selectOptions(screen.getByLabelText("Date"), "D");
    await userEvent.selectOptions(screen.getByLabelText("Description"), "N");
    await userEvent.type(screen.getByLabelText("Opening balance on the statement"), "100");
    await userEvent.type(screen.getByLabelText("Closing balance on the statement"), "200");
    await userEvent.click(screen.getByRole("button", { name: /Save this mapping/ }));
    await waitFor(() => expect(lastBody().declared_opening).toEqual({ amount: "100", currency: "INR" }));
    expect(lastBody().declared_closing).toEqual({ amount: "200", currency: "INR" });
  });
});

describe("AI reading settings", () => {
  const state = { enabled: false, provider: "anthropic", model: "m", key_set: true };

  it("saves with a key and an address, clears the key, and shows a refusal", async () => {
    fetchMock
      .mockReturnValueOnce(reply(200))
      .mockReturnValueOnce(reply(400, { detail: "Bad key" }))
      .mockReturnValueOnce(reply(400));
    render(<AiReadingSettings state={state} />);
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.selectOptions(screen.getByRole("combobox"), "openai_compatible");
    await userEvent.type(screen.getByLabelText("Address"), "https://x.example");
    await userEvent.type(screen.getByLabelText("Model"), "2");
    await userEvent.type(screen.getByLabelText(/Your API key/), "k1");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(lastBody()).toMatchObject({
      enabled: true,
      provider: "openai_compatible",
      model: "m2",
      api_key: "k1",
      base_url: "https://x.example",
    });
    await userEvent.type(screen.getByLabelText(/Your API key/), "k2");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("Bad key")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    expect(await screen.findByText("That could not be saved.")).toBeInTheDocument();
  });

  it("removes a saved key, and hides that button when none is saved", async () => {
    fetchMock.mockReturnValue(reply(200));
    const { rerender } = render(<AiReadingSettings state={state} />);
    await userEvent.click(screen.getByRole("button", { name: "Remove my key" }));
    await waitFor(() => expect(fetchMock.mock.calls[0][1].method).toBe("DELETE"));
    rerender(<AiReadingSettings state={{ ...state, key_set: false }} />);
    expect(screen.queryByRole("button", { name: "Remove my key" })).toBeNull();
  });
});

describe("connector consent", () => {
  const live = {
    id: "g1",
    client_name: "Helper",
    scopes: [],
    redaction: "standard",
    expires_at: "2026-12-01T00:00:00Z",
    last_used_at: "2026-11-01T00:00:00Z",
  };
  const gone = {
    ...live,
    id: "g2",
    client_name: "Old",
    revoked_at: "2026-11-02T00:00:00Z",
    last_used_at: null,
  };

  it("issues a token once, with changed scopes, and refuses plainly", async () => {
    fetchMock
      .mockReturnValueOnce(reply(200, { token: "tok-123" }))
      .mockReturnValueOnce(reply(400, { detail: "No" }))
      .mockReturnValueOnce(reply(400));
    render(<ConnectorConsent grants={[live, gone]} />);
    const boxes = screen.getAllByRole("checkbox");
    await userEvent.click(boxes[0]);
    await userEvent.click(boxes[0]);
    await userEvent.click(boxes[1]);
    await userEvent.selectOptions(screen.getByRole("combobox"), "strict");
    await userEvent.clear(screen.getByLabelText("Name"));
    await userEvent.type(screen.getByLabelText("Name"), "Pal");
    await userEvent.click(screen.getByRole("button", { name: /Give this access/ }));
    expect(await screen.findByText("tok-123")).toBeInTheDocument();
    expect(lastBody()).toMatchObject({ client_name: "Pal", redaction: "strict" });
    expect(lastBody().scopes).toHaveLength(4);
    await userEvent.click(screen.getByRole("button", { name: /Give this access/ }));
    expect(await screen.findByText("No")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Give this access/ }));
    expect(await screen.findByText("Access could not be given.")).toBeInTheDocument();
  });

  it("with no token in the reply shows none, and cannot be given with nothing picked", async () => {
    fetchMock.mockReturnValueOnce(reply(200));
    render(<ConnectorConsent grants={[]} />);
    await userEvent.click(screen.getByRole("button", { name: /Give this access/ }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(screen.queryByText(/shown only once/)).toBeNull();
    for (const box of screen.getAllByRole("checkbox")) await userEvent.click(box);
    expect(screen.getByRole("button", { name: /Give this access/ })).toBeDisabled();
  });

  it("removes access, or says why not", async () => {
    fetchMock
      .mockReturnValueOnce(reply(200))
      .mockReturnValueOnce(reply(500, { detail: "Stuck" }))
      .mockReturnValueOnce(reply(500));
    render(<ConnectorConsent grants={[live, gone]} />);
    expect(screen.getAllByRole("button", { name: "Remove access now" })).toHaveLength(1);
    expect(screen.getByText(/never used/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove access now" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    await userEvent.click(screen.getByRole("button", { name: "Remove access now" }));
    expect(await screen.findByText("Stuck")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove access now" }));
    expect(await screen.findByText("Access could not be removed.")).toBeInTheDocument();
  });
});

describe("mailbox settings", () => {
  const box = {
    id: "m1",
    provider: "imap",
    address: "a@x.test",
    status: "weird",
    start_date: "2026-01-01",
    last_error: "Timed out",
  };

  it("lists mailboxes with their trouble, and disconnects or says why not", async () => {
    fetchMock
      .mockReturnValueOnce(reply(200))
      .mockReturnValueOnce(reply(500, { detail: "Busy" }))
      .mockReturnValueOnce(reply(500));
    render(
      <MailboxSettings
        mailboxes={[
          box,
          {
            ...box,
            id: "m2",
            status: "active",
            last_error: null,
            senders: [{ sender_address: "s@x.test", accepts: "both" }],
          },
        ]}
      />,
    );
    expect(screen.getByText("Timed out")).toBeInTheDocument();
    expect(screen.getByText(/Collecting/)).toBeInTheDocument();
    const buttons = screen.getAllByRole("button", { name: /Disconnect/ });
    await userEvent.click(buttons[0]);
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    await userEvent.click(buttons[0]);
    expect(await screen.findByText("Busy")).toBeInTheDocument();
    await userEvent.click(buttons[0]);
    expect(await screen.findByText("That mailbox could not be disconnected.")).toBeInTheDocument();
  });

  it("connects a mailbox, or says why not, and says when none is connected", async () => {
    fetchMock
      .mockReturnValueOnce(reply(200))
      .mockReturnValueOnce(reply(400, { detail: "Wrong" }))
      .mockReturnValueOnce(reply(400));
    render(<MailboxSettings mailboxes={[]} />);
    expect(screen.getByText("No mailbox is connected.")).toBeInTheDocument();
    const connect = screen.getByRole("button", { name: "Connect this mailbox" });
    expect(connect).toBeDisabled();
    await userEvent.type(screen.getByLabelText("Email address"), "a@x.test");
    await userEvent.type(screen.getByLabelText(/App password/), "pw");
    fireEvent.change(screen.getByLabelText("Read mail since"), { target: { value: "2026-01-01" } });
    await userEvent.type(screen.getByLabelText("Sender to collect from"), "s@x.test");
    await userEvent.selectOptions(screen.getByRole("combobox"), "both");
    await userEvent.type(screen.getByLabelText(/Mail server/), "2");
    await userEvent.click(connect);
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(lastBody().senders).toEqual([{ sender_address: "s@x.test", accepts: "both" }]);
    await userEvent.type(screen.getByLabelText(/App password/), "pw");
    await userEvent.click(connect);
    expect(await screen.findByText("Wrong")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText(/App password/), "pw");
    await userEvent.click(connect);
    expect(await screen.findByText("That mailbox could not be connected.")).toBeInTheDocument();
  });
});
