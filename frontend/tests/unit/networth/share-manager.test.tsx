import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ShareManager } from "@/components/networth/ShareManager";
import { SharedWithMe } from "@/components/networth/SharedWithMe";

import { inr } from "./fixtures";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ push: vi.fn(), refresh }) }));

const candidates = [
  { id: "p1", name: "Asha" },
  { id: "p2", name: "Ravi" },
];
const grant = {
  id: "g1",
  grantee_person_id: "p1",
  granted_at: "2026-11-01T10:00:00+05:30",
  withdrawn_at: null,
  active: true,
};

const BROKEN = Symbol("broken");

function respond(ok: boolean, body: unknown = {}) {
  const fetchMock = vi
    .fn()
    .mockResolvedValue({
      ok,
      json: () => (body === BROKEN ? Promise.reject(new Error("x")) : Promise.resolve(body)),
    });
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

beforeEach(() => refresh.mockClear());
afterEach(() => vi.unstubAllGlobals());

describe("ShareManager", () => {
  it("says nobody can see the totals yet", () => {
    render(<ShareManager grants={[]} candidates={candidates} />);
    expect(screen.getByText(/Nobody yet/)).toBeInTheDocument();
  });

  it("asks for a person before sharing", async () => {
    const fetchMock = respond(true);
    render(<ShareManager grants={[]} candidates={candidates} />);
    await userEvent.click(screen.getByRole("button", { name: "Share my totals" }));
    expect(screen.getByText("Choose who to share with.")).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("shares with a chosen person and refreshes", async () => {
    const fetchMock = respond(true);
    render(<ShareManager grants={[grant]} candidates={candidates} />);
    expect(screen.queryByRole("option", { name: "Asha" })).toBeNull();
    await userEvent.selectOptions(screen.getByLabelText("Share with"), "p2");
    await userEvent.click(screen.getByRole("button", { name: "Share my totals" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const [url, init] = fetchMock.mock.calls[0];
    expect(url).toBe("/api/v1/dashboard/shares");
    expect(JSON.parse(init.body)).toEqual({ grantee_person_id: "p2" });
    expect(init.headers["Idempotency-Key"]).toBeTruthy();
  });

  it("stops sharing", async () => {
    const fetchMock = respond(true);
    render(
      <ShareManager
        grants={[grant, { ...grant, id: "g2", grantee_person_id: "unknown" }]}
        candidates={candidates}
      />,
    );
    expect(screen.getByText(/Someone in your household/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Stop sharing with Asha/ }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/dashboard/shares/g1/withdraw");
  });

  it("shows what went wrong in words", async () => {
    respond(false, { detail: "Already shared with this person." });
    render(<ShareManager grants={[]} candidates={candidates} />);
    await userEvent.selectOptions(screen.getByLabelText("Share with"), "p1");
    await userEvent.click(screen.getByRole("button", { name: "Share my totals" }));
    expect(await screen.findByText("Already shared with this person.")).toBeInTheDocument();
    expect(refresh).not.toHaveBeenCalled();
  });

  it("falls back to the title, then to a plain message", async () => {
    respond(false, { title: "Not allowed" });
    const { unmount } = render(<ShareManager grants={[]} candidates={candidates} />);
    await userEvent.selectOptions(screen.getByLabelText("Share with"), "p1");
    await userEvent.click(screen.getByRole("button", { name: "Share my totals" }));
    expect(await screen.findByText("Not allowed")).toBeInTheDocument();
    unmount();
    respond(false, BROKEN);
    render(<ShareManager grants={[]} candidates={candidates} />);
    await userEvent.selectOptions(screen.getByLabelText("Share with"), "p1");
    await userEvent.click(screen.getByRole("button", { name: "Share my totals" }));
    expect(await screen.findByText(/Couldn't save that/)).toBeInTheDocument();
  });

  it("falls back to a plain message when the problem has no words", async () => {
    respond(false, {});
    render(<ShareManager grants={[]} candidates={candidates} />);
    await userEvent.selectOptions(screen.getByLabelText("Share with"), "p1");
    await userEvent.click(screen.getByRole("button", { name: "Share my totals" }));
    expect(await screen.findByText(/Couldn't save that/)).toBeInTheDocument();
  });

  it("names an unknown grantee generically on the stop button", () => {
    render(<ShareManager grants={[{ ...grant, grantee_person_id: "zz" }]} candidates={[]} />);
    expect(screen.getByRole("button", { name: /Stop sharing with this person/ })).toBeInTheDocument();
  });
});

describe("SharedWithMe", () => {
  it("shows nothing when nobody shares", () => {
    const { container } = render(<SharedWithMe views={[]} />);
    expect(container).toBeEmptyDOMElement();
  });

  it("shows headline totals only", () => {
    render(
      <SharedWithMe
        views={[
          {
            grantor_name: "Meera",
            as_of: "2026-11-30",
            net_worth: inr("100.00"),
            assets: inr("150.00"),
            liabilities: inr("50.00"),
            net_savings: inr("10.00"),
            savings_rate: "0.1000",
          },
        ]}
      />,
    );
    expect(screen.getByRole("heading", { name: "Meera" })).toBeInTheDocument();
    expect(screen.getByText(/rate 10%/)).toBeInTheDocument();
  });
});
