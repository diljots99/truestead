import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SavedReports } from "@/components/reports/SavedReports";
import { typeLabel } from "@/lib/reports";

const fetchMock = vi.fn();
beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
const reply = (status: number, body: unknown) =>
  Promise.resolve({
    ok: status < 400,
    status,
    json: () => (body === undefined ? Promise.reject(new Error("x")) : Promise.resolve(body)),
  });
const ITEM = { id: "a1", name: "FY summary", type: "income_expense" };

describe("SavedReports", () => {
  it("shows an empty message when the list can't be read or is empty", async () => {
    fetchMock.mockReturnValueOnce(reply(200, undefined));
    render(<SavedReports />);
    expect(screen.getByText(/Loading/)).toBeInTheDocument();
    expect(await screen.findByText(/haven't saved any reports/)).toBeInTheDocument();
  });

  it("re-runs and removes", async () => {
    fetchMock
      .mockReturnValueOnce(reply(200, { results: [ITEM] }))
      .mockReturnValueOnce(reply(200, { outcome: "differences" }))
      .mockReturnValueOnce(reply(200, { outcome: "integrity_alert" }))
      .mockReturnValueOnce(reply(200, undefined))
      .mockReturnValueOnce(reply(204, undefined))
      .mockReturnValueOnce(reply(200, { results: [] }));
    render(<SavedReports />);
    expect(await screen.findByText("FY summary")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Re-run" }));
    expect(await screen.findByText(/Some figures have changed/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Re-run" }));
    expect(await screen.findByText(/no longer matches/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Re-run" }));
    expect(await screen.findByText(/Couldn't re-run/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(await screen.findByText(/haven't saved any reports/)).toBeInTheDocument();
  });

  it("labels unknown types as they are", () => {
    expect(typeLabel("mystery")).toBe("mystery");
  });
});
