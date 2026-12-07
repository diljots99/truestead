import { fireEvent, render, screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { LateFeeForm } from "@/components/properties/LateFeeForm";
import { ReceiptForm } from "@/components/properties/ReceiptForm";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));

function reply(ok: boolean, body: unknown = {}) {
  return vi.fn().mockResolvedValue({ ok, json: async () => body });
}

beforeEach(() => {
  refresh.mockClear();
});

describe("ReceiptForm", () => {
  it("asks for a receipt over the period and confirms", async () => {
    const fetchMock = reply(true);
    vi.stubGlobal("fetch", fetchMock);
    render(<ReceiptForm tenancyId="t1" />);
    fireEvent.change(screen.getByLabelText("From"), { target: { value: "2026-09-01" } });
    fireEvent.change(screen.getByLabelText("To"), { target: { value: "2026-10-31" } });
    fireEvent.click(screen.getByRole("button", { name: "Make receipt" }));
    expect(await screen.findByText("Receipt saved to your documents.")).toBeInTheDocument();
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/tenancies/t1/rent-receipts");
    expect(JSON.parse(init.body)).toEqual({ from: "2026-09-01", to: "2026-10-31" });
  });
  it("shows the refusal in plain words", async () => {
    vi.stubGlobal("fetch", reply(false, { detail: "No rent was received in that period." }));
    render(<ReceiptForm tenancyId="t1" />);
    fireEvent.click(screen.getByRole("button", { name: "Make receipt" }));
    expect(await screen.findByText("No rent was received in that period.")).toBeInTheDocument();
  });
});

describe("LateFeeForm", () => {
  it("saves the rule from a date", async () => {
    const fetchMock = reply(true);
    vi.stubGlobal("fetch", fetchMock);
    render(<LateFeeForm tenancyId="t1" />);
    fireEvent.change(screen.getByLabelText("How the fee is worked out"), { target: { value: "per_day" } });
    fireEvent.change(screen.getByLabelText("Fee amount or percentage"), { target: { value: "50" } });
    fireEvent.change(screen.getByLabelText("Days of grace"), { target: { value: "3" } });
    fireEvent.change(screen.getByLabelText("Most you will charge for one month (optional)"), {
      target: { value: "900" },
    });
    fireEvent.change(screen.getByLabelText("Starts on"), { target: { value: "2026-10-01" } });
    fireEvent.click(screen.getByRole("button", { name: "Save rule" }));
    expect(await screen.findByText("Late-fee rule saved.")).toBeInTheDocument();
    const [, init] = fetchMock.mock.calls[0];
    expect(init.method).toBe("PUT");
    expect(JSON.parse(init.body)).toMatchObject({ basis: "per_day", value: "50", grace_days: 3, cap: "900" });
  });
  it("shows a refusal", async () => {
    vi.stubGlobal("fetch", reply(false, { detail: "Choose a fee basis from the list." }));
    render(<LateFeeForm tenancyId="t1" />);
    fireEvent.click(screen.getByRole("button", { name: "Save rule" }));
    expect(await screen.findByText("Choose a fee basis from the list.")).toBeInTheDocument();
  });
});
