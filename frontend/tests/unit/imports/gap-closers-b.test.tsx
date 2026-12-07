import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { AiReadingSettings } from "@/components/imports/AiReadingSettings";
import { ColumnMapper } from "@/components/imports/ColumnMapper";
import { ImportActions } from "@/components/imports/ImportActions";
import { MonthOverview } from "@/components/imports/MonthOverview";
import { ReviewReasonCard } from "@/components/imports/ReviewReasonCard";
import { ReviewSplitView } from "@/components/imports/ReviewSplitView";
import { UploadStatements } from "@/components/imports/UploadStatements";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/components/documents/DocumentViewer", () => ({ DocumentViewer: () => null }));

const fetchMock = vi.fn();
const reply = (status: number, body: object = {}) =>
  Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) });
const notJson = (status: number) =>
  Promise.resolve({ ok: status < 400, status, json: () => Promise.reject(new Error("no body")) });
beforeEach(() => {
  fetchMock.mockReset();
  refresh.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const money = (amount: string) => ({ amount, currency: "INR" });
const line = (n: number, extra: object = {}) =>
  ({
    id: `l${n}`,
    ordinal: n,
    line_date: "2026-10-05",
    narration: `NARR ${n}`,
    amount: money("40.00"),
    direction: "debit",
    dup_status: "new",
    corrected: false,
    location: { page: 1, bbox: [0.1, 0.2, 0.5, 0.25] },
    ...extra,
  }) as never;

describe("answers that are not JSON", () => {
  it("still shows the plain refusal", async () => {
    fetchMock.mockReturnValueOnce(notJson(500));
    render(<ImportActions importId="i1" state="ready" />);
    await userEvent.click(screen.getByRole("button", { name: "Post this statement" }));
    expect(await screen.findByText(/Nothing was changed/)).toBeInTheDocument();
  });

  it("an upload with no readable answer is not accepted", async () => {
    fetchMock.mockReturnValueOnce(notJson(500));
    render(<UploadStatements />);
    const file = new File(["x"], "a.pdf", { type: "application/pdf" });
    await userEvent.upload(document.getElementById("statement-files") as HTMLInputElement, file, {
      applyAccept: false,
    });
    expect(await screen.findByText("That file was not accepted. Try again.")).toBeInTheDocument();
  });

  it("an upload change with no files does nothing", () => {
    render(<UploadStatements />);
    const input = document.getElementById("statement-files") as HTMLInputElement;
    Object.defineProperty(input, "files", { value: null, configurable: true });
    fireEvent.change(input);
    expect(fetchMock).not.toHaveBeenCalled();
  });
});

describe("mapping and AI settings refusals", () => {
  it("shows the mapping refusal, with and without a reason", async () => {
    fetchMock
      .mockReturnValueOnce(reply(400, { detail: "Pick a date column" }))
      .mockReturnValueOnce(reply(400));
    render(<ColumnMapper importId="i1" header={["D", "N"]} rows={[]} />);
    await userEvent.selectOptions(screen.getByLabelText("Date"), "D");
    await userEvent.selectOptions(screen.getByLabelText("Description"), "N");
    const save = screen.getByRole("button", { name: /Save this mapping/ });
    await userEvent.click(save);
    expect(await screen.findByText("Pick a date column")).toBeInTheDocument();
    await userEvent.click(save);
    expect(await screen.findByText("That mapping could not be saved.")).toBeInTheDocument();
  });

  it("hides the balance boxes once a balance column is chosen", async () => {
    render(<ColumnMapper importId="i1" header={["D", "B"]} rows={[]} />);
    await userEvent.selectOptions(screen.getByLabelText("Balance"), "B");
    expect(screen.queryByLabelText("Opening balance on the statement")).toBeNull();
  });

  it("saves with no key and no address, and with a saved address", async () => {
    fetchMock.mockReturnValue(reply(200));
    const state = {
      enabled: true,
      provider: "openai_compatible",
      model: "m",
      base_url: "https://p.example",
      key_set: false,
    };
    render(<AiReadingSettings state={state} />);
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(body.base_url).toBe("https://p.example");
    expect(body.api_key).toBeUndefined();
    await userEvent.clear(screen.getByLabelText("Address"));
    await userEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(2));
    expect(JSON.parse(fetchMock.mock.calls[1][1].body).base_url).toBeUndefined();
  });
});

describe("month overview words", () => {
  it("shows unknown statuses as they are, a plain link, and nothing needed", () => {
    render(
      <MonthOverview
        month="2026-10"
        rows={[
          { account_id: "a", name: "A", status: "odd", import_id: "i1", review_reasons: ["unheard_of"] },
          { account_id: "b", name: "B", status: "posted", import_id: "i2" },
          { account_id: "c", name: "C", status: "not_expected" },
        ]}
      />,
    );
    expect(screen.getByText("odd")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "unheard_of" })).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open" })).toBeInTheDocument();
    expect(screen.getByText("Nothing")).toBeInTheDocument();
  });
});

describe("review reason card", () => {
  const item = (reason: string, detail: object = {}) => ({ reason, action: "Do it", detail }) as never;

  it("shows an unknown reason as it is, and a refusal with and without words", async () => {
    fetchMock.mockReturnValueOnce(reply(400, { detail: "Wrong password" })).mockReturnValueOnce(reply(400));
    const { rerender } = render(
      <ReviewReasonCard item={item("password_needed")} importId="i1" isSheet={false} />,
    );
    await userEvent.type(screen.getByLabelText("Password for this file"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Open this file" }));
    expect(await screen.findByText("Wrong password")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Open this file" }));
    expect(await screen.findByText(/Nothing was changed/)).toBeInTheDocument();
    rerender(<ReviewReasonCard item={item("brand_new_reason")} importId="i1" isSheet={false} />);
    expect(screen.getByRole("heading", { name: "brand_new_reason" })).toBeInTheDocument();
  });

  it("lists candidates without an ending, and a new account with and without a prefill", () => {
    const candidates = [{ account_id: "a1", name: "Wallet", last4: null }] as never;
    const { rerender } = render(
      <ReviewReasonCard
        item={item("account_needed", { prefill: { last4: "9876" } })}
        importId="i1"
        isSheet={false}
        candidates={candidates}
      />,
    );
    expect(screen.getByRole("option", { name: /Wallet/ })).toBeInTheDocument();
    expect(screen.getByText("Ends in 9876")).toBeInTheDocument();
    rerender(<ReviewReasonCard item={item("account_needed")} importId="i1" isSheet={false} />);
    expect(screen.queryByText(/Ends in/)).toBeNull();
  });

  it("words the confirm button for the opening gap and for the others", () => {
    const { rerender } = render(<ReviewReasonCard item={item("opening_gap")} importId="i1" isSheet />);
    expect(screen.getByRole("button", { name: "Accept this opening balance" })).toBeInTheDocument();
    rerender(<ReviewReasonCard item={item("ai_read_review")} importId="i1" isSheet />);
    expect(screen.getByRole("button", { name: "I have checked this" })).toBeInTheDocument();
  });
});

describe("review split view corners", () => {
  it("shows a bare UPI line, an unknown status and a credit, and cancels a correction", async () => {
    render(
      <ReviewSplitView
        importId="i1"
        documentId="d1"
        posted={false}
        matches={[]}
        lines={[line(1, { upi: {}, direction: "credit", dup_status: "strange" })]}
      />,
    );
    expect(screen.getByText("UPI")).toBeInTheDocument();
    expect(screen.getByText("strange")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "1" }));
    await userEvent.click(screen.getByRole("button", { name: "Cancel" }));
    expect(screen.queryByRole("button", { name: "Save correction" })).toBeNull();
  });

  it("says why a correction or a decision was not saved when no reason comes back", async () => {
    fetchMock.mockReturnValueOnce(reply(422)).mockReturnValueOnce(reply(422));
    const match = {
      id: "m1",
      line_id: "l1",
      state: "proposed",
      entry_summary: { date: "2026-10-05", description: "ATM" },
    };
    render(
      <ReviewSplitView importId="i1" documentId="d1" posted={false} matches={[match]} lines={[line(1)]} />,
    );
    await userEvent.click(screen.getByRole("button", { name: "It is the same" }));
    expect(await screen.findByText("That decision was not saved.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "1" }));
    await userEvent.type(screen.getByLabelText("Why is it being corrected?"), "misread");
    await userEvent.click(screen.getByRole("button", { name: "Save correction" }));
    expect(await screen.findByText("That correction was not saved.")).toBeInTheDocument();
  });
});
