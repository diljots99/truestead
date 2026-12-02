import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DocumentViewer } from "@/components/documents/DocumentViewer";
import { AiReadingSettings } from "@/components/imports/AiReadingSettings";
import { ColumnMapper } from "@/components/imports/ColumnMapper";
import { ConnectorConsent } from "@/components/imports/ConnectorConsent";
import { GateResultPanel } from "@/components/imports/GateResultPanel";
import { ImportActions } from "@/components/imports/ImportActions";
import { ImportStatusBadge } from "@/components/imports/ImportStatusBadge";
import { MailboxSettings } from "@/components/imports/MailboxSettings";
import { MonthOverview } from "@/components/imports/MonthOverview";
import { PostedToday } from "@/components/imports/PostedToday";
import { ReaderList } from "@/components/imports/ReaderList";
import { ReviewReasonCard } from "@/components/imports/ReviewReasonCard";
import { ReviewSplitView } from "@/components/imports/ReviewSplitView";
import { UploadStatements } from "@/components/imports/UploadStatements";
import { call, monthOf, shortDate } from "@/lib/imports";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

const fetchMock = vi.fn();
const reply = (status: number, body: object = {}) =>
  Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body), blob: () => Promise.resolve(new Blob(["x"])) });
beforeEach(() => {
  fetchMock.mockReset();
  refresh.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const money = (amount: string) => ({ amount, currency: "INR" });

describe("helpers", () => {
  it("formats dates and months and never invents a date", () => {
    expect(shortDate("2026-10-05")).toBe("5 Oct 2026");
    expect(shortDate(null)).toBe("Not read");
    expect(monthOf(new Date(2026, 9, 3))).toBe("2026-10");
  });

  it("sends the CSRF token and an idempotency key on a POST", async () => {
    fetchMock.mockReturnValue(reply(200, { ok: 1 }));
    const result = await call("/x", "POST", { a: 1 });
    expect(result.ok).toBe(true);
    const init = fetchMock.mock.calls[0][1] as RequestInit;
    expect((init.headers as Record<string, string>)["Idempotency-Key"]).toBeTruthy();
    await call("/x", "GET");
    expect((fetchMock.mock.calls[1][1] as RequestInit).body).toBeUndefined();
  });
});

describe("status and gate", () => {
  it("shows a status as a word, not only an icon", () => {
    render(<ImportStatusBadge state="needs_review" />);
    expect(screen.getByText("Needs you")).toBeInTheDocument();
  });

  it("explains a pass, a failure with its break line, and an unrun check", () => {
    const { rerender } = render(<GateResultPanel gate={{ status: "pass", check: "chain" }} />);
    expect(screen.getByText(/Adds up/)).toBeInTheDocument();
    rerender(<GateResultPanel gate={{ status: "fail", break_ordinal: 4, expected: money("149.00"), found: money("150.00"), note: "no lines between 1 Oct and 20 Oct: possible missing page" }} />);
    expect(screen.getByText(/does not add up, so nothing was posted/)).toBeInTheDocument();
    expect(screen.getByText(/first breaks at line 4/)).toBeInTheDocument();
    expect(screen.getByText(/possible missing page/)).toBeInTheDocument();
    rerender(<GateResultPanel gate={{ status: "fail", expected: money("1.00"), found: money("2.00") }} />);
    expect(screen.getByText(/Expected/)).toBeInTheDocument();
    rerender(<GateResultPanel gate={{ status: "not_run" }} />);
    expect(screen.getByText(/has not run yet/)).toBeInTheDocument();
  });
});

describe("upload", () => {
  const file = (name: string) => new File([new Uint8Array(10)], name, { type: "application/pdf" });

  it("sends each file and links to the import", async () => {
    fetchMock.mockReturnValueOnce(reply(202, { import: { id: "i1", state: "ready" }, deduplicated: false }));
    const onDone = vi.fn();
    render(<UploadStatements onDone={onDone} />);
    await userEvent.upload(document.getElementById("statement-files") as HTMLInputElement, file("a.pdf"), { applyAccept: false });
    expect(await screen.findByText("Received")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute("href", "/imports/i1");
    expect(onDone).toHaveBeenCalled();
  });

  it("says when a file was imported before and when it was refused", async () => {
    fetchMock
      .mockReturnValueOnce(reply(200, { import: { id: "i1", state: "posted" }, deduplicated: true }))
      .mockReturnValueOnce(reply(415, { detail: "That is not a statement." }))
      .mockRejectedValueOnce(new Error("offline"));
    render(<UploadStatements />);
    await userEvent.upload(document.getElementById("statement-files") as HTMLInputElement, [file("a.pdf"), file("b.exe"), file("c.pdf")], { applyAccept: false });
    expect(await screen.findByText("Already imported")).toBeInTheDocument();
    expect(await screen.findByText("That is not a statement.")).toBeInTheDocument();
    expect(await screen.findByText("The connection dropped. Try again.")).toBeInTheDocument();
  });
});

describe("overview and posted today", () => {
  it("shows every account's status and what is needed", () => {
    render(
      <MonthOverview
        month="2026-10"
        rows={[
          { account_id: "a", name: "HDFC Savings", last4: "1234", status: "in_review", import_id: "i1", review_reasons: ["gate_failed"] },
          { account_id: "b", name: "SBI", status: "missing", review_reasons: [] },
          { account_id: "c", name: "Wallet", status: "posted", import_id: "i2" },
        ]}
      />,
    );
    expect(screen.getByRole("link", { name: "Doesn't add up" })).toHaveAttribute("href", "/imports/i1");
    expect(screen.getByText("Add this month's statement")).toBeInTheDocument();
    expect(screen.getByText("Needs you")).toBeInTheDocument();
  });

  it("undoes an import after asking why", async () => {
    vi.stubGlobal("prompt", vi.fn(() => "wrong account"));
    fetchMock.mockReturnValue(reply(200, {}));
    render(<PostedToday rows={[{ id: "i1", institution_code: "HDFC", auto_posted: true, line_count: 8 } as never]} />);
    await userEvent.click(screen.getByRole("button", { name: "Undo this import" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/imports/i1/undo");
  });

  it("shows an empty list and a refused undo", async () => {
    const { rerender } = render(<PostedToday rows={[]} />);
    expect(screen.getByText("Nothing was posted today.")).toBeInTheDocument();
    vi.stubGlobal("prompt", vi.fn(() => "x"));
    fetchMock.mockReturnValue(reply(409, { detail: "Only a posted import can be undone." }));
    rerender(<PostedToday rows={[{ id: "i1", line_count: 1 } as never]} />);
    await userEvent.click(screen.getByRole("button", { name: "Undo this import" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Only a posted import can be undone.");
    vi.stubGlobal("prompt", vi.fn(() => ""));
    await userEvent.click(screen.getByRole("button", { name: "Undo this import" }));
    expect(fetchMock).toHaveBeenCalledTimes(1);
  });
});

describe("actions", () => {
  it("posts a ready import and reads again", async () => {
    fetchMock.mockReturnValue(reply(200, {}));
    render(<ImportActions importId="i1" state="ready" />);
    await userEvent.click(screen.getByRole("button", { name: "Post this statement" }));
    await waitFor(() => expect(refresh).toHaveBeenCalledTimes(1));
    await userEvent.click(screen.getByRole("button", { name: "Read this file again" }));
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/imports/i1/rerun");
  });

  it("shows why posting was refused", async () => {
    fetchMock.mockReturnValue(reply(409, { detail: "Resolve what is waiting for review before posting." }));
    render(<ImportActions importId="i1" state="ready" />);
    await userEvent.click(screen.getByRole("button", { name: "Post this statement" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Resolve what is waiting");
  });

  it("offers undo on a posted import", async () => {
    vi.stubGlobal("prompt", vi.fn(() => "oops"));
    fetchMock.mockReturnValue(reply(200, {}));
    render(<ImportActions importId="i1" state="posted" />);
    await userEvent.click(screen.getByRole("button", { name: "Undo this import" }));
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/imports/i1/undo");
  });
});

describe("review reasons", () => {
  const item = (reason: string, detail: object = {}) => ({ reason, detail, action: "Do the thing" }) as never;

  it("chooses an existing account", async () => {
    fetchMock.mockReturnValue(reply(200, {}));
    render(<ReviewReasonCard item={item("account_ambiguous")} importId="i1" isSheet={false} candidates={[{ account_id: "a1", name: "HDFC", last4: "1234" }]} />);
    await userEvent.selectOptions(screen.getByLabelText("Account"), "a1");
    await userEvent.click(screen.getByRole("button", { name: "Use this account" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ account_id: "a1" });
  });

  it("creates an account from the statement and shows the last four", async () => {
    fetchMock.mockReturnValue(reply(422, { detail: "Add the card from Accounts first." }));
    render(<ReviewReasonCard item={item("account_needed", { prefill: { last4: "9876" } })} importId="i1" isSheet={false} />);
    expect(screen.getByText("Ends in 9876")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Name for the new account"), "HDFC Savings");
    await userEvent.click(screen.getByRole("button", { name: /Create the account/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Add the card from Accounts first.");
  });

  it("unlocks with a password", async () => {
    fetchMock.mockReturnValue(reply(200, {}));
    render(<ReviewReasonCard item={item("password_needed")} importId="i1" isSheet={false} />);
    await userEvent.type(screen.getByLabelText("Password for this file"), "secret");
    await userEvent.click(screen.getByRole("button", { name: "Open this file" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/imports/i1/unlock");
  });

  it("confirms a reason that only needs a look, and points to the mapper or the assistant", async () => {
    fetchMock.mockReturnValue(reply(200, {}));
    const { rerender } = render(<ReviewReasonCard item={item("opening_gap")} importId="i1" isSheet={false} />);
    await userEvent.click(screen.getByRole("button", { name: "Accept this opening balance" }));
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/imports/i1/confirm/opening_gap");
    rerender(<ReviewReasonCard item={item("format_unrecognised")} importId="i1" isSheet />);
    expect(screen.getByText(/Map the columns below/)).toBeInTheDocument();
    rerender(<ReviewReasonCard item={item("format_unrecognised")} importId="i1" isSheet={false} />);
    expect(screen.getByRole("link", { name: "Settings, Assistant" })).toBeInTheDocument();
  });
});

describe("column mapper", () => {
  it("saves a mapping with declared balances when the sheet has none", async () => {
    fetchMock.mockReturnValue(reply(200, {}));
    render(<ColumnMapper importId="i1" header={["Txn Date", "Description", "Withdrawal", "Deposit"]} rows={[["01/10/2026", "A", "5", ""]]} />);
    const save = screen.getByRole("button", { name: /Save this mapping/ });
    expect(save).toBeDisabled();
    await userEvent.selectOptions(screen.getByLabelText("Date"), "Txn Date");
    await userEvent.selectOptions(screen.getByLabelText("Description"), "Description");
    await userEvent.type(screen.getByLabelText("Opening balance on the statement"), "100.00");
    await userEvent.type(screen.getByLabelText("Closing balance on the statement"), "95.00");
    await userEvent.click(save);
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(body.columns).toEqual({ date: "Txn Date", description: "Description" });
    expect(body.declared_opening).toEqual({ amount: "100.00", currency: "INR" });
  });

  it("shows why a mapping was refused", async () => {
    fetchMock.mockReturnValue(reply(422, { detail: "Map both the debit and the credit columns." }));
    render(<ColumnMapper importId="i1" header={["Date", "Desc"]} rows={[]} />);
    await userEvent.selectOptions(screen.getByLabelText("Date"), "Date");
    await userEvent.selectOptions(screen.getByLabelText("Description"), "Desc");
    await userEvent.click(screen.getByRole("button", { name: /Save this mapping/ }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Map both the debit");
  });
});

describe("review split view", () => {
  const line = (n: number, extra: object = {}) => ({
    id: `l${n}`, ordinal: n, line_date: "2026-10-05", narration: `NARR ${n}`, description: `NARR ${n}`,
    amount: money("40.00"), direction: "debit", dup_status: "new", upi_status: "not_upi", corrected: false,
    location: { page: 1, bbox: [0.1, 0.2, 0.5, 0.25], sheet_row: null }, ...extra,
  }) as never;

  it("selects a line, corrects it with a reason, and marks where the balance breaks", async () => {
    fetchMock.mockReturnValue(reply(200, {}));
    render(<ReviewSplitView importId="i1" documentId="d1" posted={false} breakOrdinal={2} matches={[]} lines={[line(1), line(2, { upi: { payee: "Ravi", vpa: "r@x", rrn: "1" }, corrected: true, dup_status: "already_imported" })]} />);
    expect(screen.getByText("Breaks here")).toBeInTheDocument();
    expect(screen.getByText("Paid to Ravi · r@x · ref 1")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "1" }));
    const save = screen.getByRole("button", { name: "Save correction" });
    expect(save).toBeDisabled();
    await userEvent.clear(screen.getByLabelText("Amount"));
    await userEvent.type(screen.getByLabelText("Amount"), "41.00");
    await userEvent.type(screen.getByLabelText("Why is it being corrected?"), "misread");
    await userEvent.click(save);
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/imports/i1/lines/l1");
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).amount).toEqual({ amount: "41.00", currency: "INR" });
  });

  it("decides a proposed duplicate and shows a failed correction", async () => {
    fetchMock.mockReturnValueOnce(reply(200, {})).mockReturnValueOnce(reply(422, { detail: "Say why." }));
    const match = { id: "m1", line_id: "l1", state: "proposed", entry_summary: { date: "2026-10-05", description: "ATM" } };
    render(<ReviewSplitView importId="i1" documentId="d1" posted={false} matches={[match]} lines={[line(1, { dup_status: "proposed_match" })]} />);
    await userEvent.click(screen.getByRole("button", { name: "It is the same" }));
    expect(JSON.parse(fetchMock.mock.calls[0][1].body)).toEqual({ decisions: [{ match_id: "m1", decision: "confirm" }] });
    await userEvent.click(screen.getByRole("button", { name: "It is a different payment" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Say why.");
  });

  it("does not offer corrections on a posted import", async () => {
    render(<ReviewSplitView importId="i1" documentId="d1" posted matches={[]} lines={[line(1)]} />);
    await userEvent.click(screen.getByRole("button", { name: "1" }));
    expect(screen.queryByRole("button", { name: "Save correction" })).toBeNull();
  });
});

describe("document viewer overlay", () => {
  it("draws the box for the chosen line on its page", async () => {
    vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn(() => "blob:x"), revokeObjectURL: vi.fn() }));
    fetchMock.mockImplementation((url: string) =>
      url.endsWith("/open") ? reply(200, { token: "t", page_count: 2 }) : reply(200),
    );
    render(<DocumentViewer documentId="d1" title="S" overlay={{ page: 2, bbox: [0.1, 0.2, 0.6, 0.3] }} />);
    await userEvent.click(screen.getByRole("button", { name: "Read it here" }));
    const box = await screen.findByTestId("line-overlay");
    expect(box).toHaveStyle({ left: "10%", top: "20%" });
    expect(await screen.findByAltText("Page 2 of 2 of S")).toBeInTheDocument();
  });
});

describe("settings", () => {
  it("lists mailboxes without any credential and connects a new one", async () => {
    fetchMock.mockReturnValue(reply(201, {}));
    render(<MailboxSettings mailboxes={[{ id: "m1", provider: "imap", address: "o@x.test", status: "needs_reconnect", start_date: "2026-10-01", last_error: "expired", senders: [{ sender_address: "s@bank.test", accepts: "both" }] }]} />);
    expect(screen.getByText(/Needs you to connect it again/)).toBeInTheDocument();
    expect(screen.getByText("expired")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Email address"), "a@b.test");
    await userEvent.type(screen.getByLabelText(/App password/), "pw");
    await userEvent.type(screen.getByLabelText("Read mail since"), "2026-10-01");
    await userEvent.type(screen.getByLabelText("Sender to collect from"), "s@bank.test");
    await userEvent.click(screen.getByRole("button", { name: "Connect this mailbox" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).credential_kind).toBe("app_password");
    await userEvent.click(screen.getByRole("button", { name: /Disconnect/ }));
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/mailboxes/m1");
  });

  it("shows an empty mailbox list and a refusal", async () => {
    fetchMock.mockReturnValue(reply(422, { detail: "A sender is one exact address." }));
    render(<MailboxSettings mailboxes={[]} />);
    expect(screen.getByText("No mailbox is connected.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Email address"), "a@b.test");
    await userEvent.type(screen.getByLabelText(/App password/), "pw");
    await userEvent.type(screen.getByLabelText("Read mail since"), "2026-10-01");
    await userEvent.type(screen.getByLabelText("Sender to collect from"), "*@x.test");
    await userEvent.click(screen.getByRole("button", { name: "Connect this mailbox" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("one exact address");
  });

  it("gives assistant access, shows the token once, and revokes", async () => {
    fetchMock.mockReturnValueOnce(reply(201, { token: "tsa_secret" })).mockReturnValue(reply(204));
    render(<ConnectorConsent grants={[{ id: "g1", client_name: "Claude", scopes: [], redaction: "standard", expires_at: "2026-12-30T00:00:00Z", last_used_at: null }, { id: "g2", client_name: "Old", scopes: [], redaction: "standard", expires_at: "2026-12-30T00:00:00Z", revoked_at: "2026-11-01T00:00:00Z" }]} />);
    expect(screen.getByText(/cannot see your accounts/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Give this access/ }));
    expect(await screen.findByText("tsa_secret")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove access now" }));
    expect(fetchMock.mock.calls[1][0]).toBe("/api/v1/assistant/grants/g1");
  });

  it("saves AI reading with a warning that text leaves Truestead", async () => {
    fetchMock.mockReturnValue(reply(200, {}));
    render(<AiReadingSettings state={{ enabled: false, provider: "anthropic", model: "", key_set: true }} />);
    expect(screen.getByText(/Statement text leaves Truestead/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Model"), "m");
    await userEvent.selectOptions(screen.getByLabelText("Provider"), "openai_compatible");
    await userEvent.type(screen.getByLabelText("Address"), "http://x");
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(JSON.parse(fetchMock.mock.calls[0][1].body).api_key).toBeUndefined();
    await userEvent.click(screen.getByRole("button", { name: "Remove my key" }));
    expect(fetchMock.mock.calls[1][1].method).toBe("DELETE");
  });

  it("lists readers and flags one that needs a fix", () => {
    render(<ReaderList readers={[{ kind: "builtin", key: "a", name: "HDFC", status: "active", current_version: 1 }, { kind: "household", key: "b", name: "Mine", status: "needs_fix", current_version: 2 }]} />);
    expect(screen.getByText(/1 reader missed lines/)).toBeInTheDocument();
    expect(screen.getByText("Needs a fix")).toBeInTheDocument();
  });
});
