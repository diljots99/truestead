import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ColumnMapper } from "@/components/imports/ColumnMapper";
import { PostedToday } from "@/components/imports/PostedToday";
import { ReaderList } from "@/components/imports/ReaderList";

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

describe("reader list words", () => {
  it("says one reader missed lines, and shows unknown kinds and statuses as they are", () => {
    render(<ReaderList readers={[{ kind: "other", key: "x", name: "Odd", status: "paused" }]} />);
    expect(screen.queryByRole("alert")).toBeNull();
    expect(screen.getByText("other")).toBeInTheDocument();
    expect(screen.getByText("paused")).toBeInTheDocument();
    expect(screen.getByText("1")).toBeInTheDocument();
  });

  it("says readers, plural, when several need a fix", () => {
    render(
      <ReaderList
        readers={[
          { kind: "builtin", key: "a", name: "A", status: "needs_fix" },
          { kind: "mapping", key: "b", name: "B", status: "needs_fix" },
          { kind: "household", key: "c", name: "C", status: "retired" },
        ]}
      />,
    );
    expect(screen.getByText(/2 readers missed lines/)).toBeInTheDocument();
    expect(screen.getByText("Retired")).toBeInTheDocument();
  });
});

describe("posted today edge cases", () => {
  it("does nothing when the prompt is cancelled, and shows the default refusal", async () => {
    const row = { id: "i1", auto_posted: false } as never;
    render(<PostedToday rows={[row]} />);
    vi.stubGlobal("prompt", vi.fn(() => null));
    await userEvent.click(screen.getByRole("button", { name: "Undo this import" }));
    expect(fetchMock).not.toHaveBeenCalled();
    vi.stubGlobal("prompt", vi.fn(() => "reason"));
    fetchMock.mockReturnValue(reply(500, {}));
    await userEvent.click(screen.getByRole("button", { name: "Undo this import" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Nothing changed");
    expect(screen.getByText(/posted by you/)).toBeInTheDocument();
  });
});

describe("column mapper choices", () => {
  it("changes the date format and amount style", async () => {
    fetchMock.mockReturnValue(reply(200, {}));
    render(<ColumnMapper importId="i1" header={["Date", "Desc", "Amt"]} rows={[]} />);
    await userEvent.selectOptions(screen.getByLabelText("Date"), "Date");
    await userEvent.selectOptions(screen.getByLabelText("Description"), "Desc");
    await userEvent.selectOptions(screen.getByLabelText("How dates are written"), "YYYY-MM-DD");
    await userEvent.selectOptions(screen.getByLabelText("How amounts are shown"), "signed_amount");
    await userEvent.click(screen.getByRole("button", { name: /Save this mapping/ }));
    await waitFor(() => expect(fetchMock).toHaveBeenCalled());
    const body = JSON.parse(fetchMock.mock.calls[0][1].body);
    expect(JSON.stringify(body)).toContain("YYYY-MM-DD");
    expect(JSON.stringify(body)).toContain("signed_amount");
  });
});
