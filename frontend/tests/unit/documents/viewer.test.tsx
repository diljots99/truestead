import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { DocumentViewer } from "@/components/documents/DocumentViewer";

const fetchMock = vi.fn();
const revoke = vi.fn();
beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
  vi.stubGlobal("URL", Object.assign(URL, { createObjectURL: vi.fn((b: Blob) => `blob:${b.size}`), revokeObjectURL: revoke }));
});
afterEach(() => vi.unstubAllGlobals());

const json = (status: number, body: object) => Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) });
const image = () => Promise.resolve({ ok: true, status: 200, blob: () => Promise.resolve(new Blob(["x"])) });

async function openIt() {
  await userEvent.click(screen.getByRole("button", { name: "Read it here" }));
}

describe("DocumentViewer", () => {
  it("opens, shows page one, sends the token in a header and pages through", async () => {
    fetchMock.mockImplementation((url: string, init?: RequestInit) => {
      if (url.endsWith("/open")) return json(200, { token: "tok", page_count: 2 });
      expect((init?.headers as Record<string, string>)["X-View-Token"]).toBe("tok");
      expect(url).not.toContain("tok");
      return image();
    });
    const { unmount } = render(<DocumentViewer documentId="d1" title="Tea receipt" />);
    expect(screen.getByRole("link", { name: /Download the original/ })).toHaveAttribute("href", "/api/v1/documents/d1/download");
    await openIt();
    expect(await screen.findByAltText("Page 1 of 2 of Tea receipt")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Previous page" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Next page" }));
    expect(await screen.findByAltText("Page 2 of 2 of Tea receipt")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Next page" })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Previous page" }));
    await userEvent.click(screen.getByRole("button", { name: "Zoom in" }));
    await userEvent.click(screen.getByRole("button", { name: "Zoom out" }));
    await userEvent.click(screen.getByRole("button", { name: "Zoom out" }));
    expect(screen.getByRole("button", { name: "Zoom out" })).toBeDisabled();
    unmount();
    expect(revoke).toHaveBeenCalled();
  });

  it("pages with the arrow keys", async () => {
    fetchMock.mockImplementation((url: string) => (url.endsWith("/open") ? json(200, { token: "t", page_count: 3 }) : image()));
    render(<DocumentViewer documentId="d1" title="T" />);
    await openIt();
    const region = (await screen.findByAltText("Page 1 of 3 of T")).parentElement as HTMLElement;
    region.focus();
    await userEvent.keyboard("{ArrowRight}");
    expect(await screen.findByAltText("Page 2 of 3 of T")).toBeInTheDocument();
    await userEvent.keyboard("{ArrowLeft}");
    expect(await screen.findByAltText("Page 1 of 3 of T")).toBeInTheDocument();
    await userEvent.keyboard("{ArrowLeft}");
    expect(screen.getByAltText("Page 1 of 3 of T")).toBeInTheDocument();
  });

  it("asks for re-authentication, and says when a file is locked or not viewable", async () => {
    fetchMock.mockReturnValueOnce(json(401, { code: "reauthentication_required" }));
    const { unmount } = render(<DocumentViewer documentId="d1" title="T" />);
    await openIt();
    expect(await screen.findByText(/Confirm it's you to open this sensitive document/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Confirm it's you" }).getAttribute("href")).toContain("/api/auth/reauthenticate/");
    unmount();
    fetchMock.mockReturnValueOnce(json(409, { code: "document_locked" }));
    const second = render(<DocumentViewer documentId="d1" title="T" />);
    await openIt();
    expect(await screen.findByText("This file is password protected")).toBeInTheDocument();
    second.unmount();
    fetchMock.mockReturnValueOnce(json(415, { code: "not_viewable_in_app" }));
    render(<DocumentViewer documentId="d1" title="T" />);
    await openIt();
    expect(await screen.findByText("This kind of file can't be shown here")).toBeInTheDocument();
  });

  it("shows an error with a retry, for a refusal and for a network failure", async () => {
    fetchMock.mockReturnValueOnce(json(500, { detail: "Server trouble." }));
    render(<DocumentViewer documentId="d1" title="T" />);
    await openIt();
    expect(await screen.findByText("Server trouble.")).toBeInTheDocument();
    fetchMock.mockRejectedValueOnce(new Error("offline"));
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Check your connection and try again.")).toBeInTheDocument();
    fetchMock.mockReturnValueOnce(json(500, {}));
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Couldn't open this document.")).toBeInTheDocument();
  });

  it("shows a page error with a retry that works", async () => {
    let fail = true;
    fetchMock.mockImplementation((url: string) => {
      if (url.endsWith("/open")) return json(200, { token: "t", page_count: 1 });
      if (fail) return Promise.resolve({ ok: false, status: 500 });
      return image();
    });
    render(<DocumentViewer documentId="d1" title="T" />);
    await openIt();
    expect(await screen.findByText("Couldn't show this page")).toBeInTheDocument();
    fail = false;
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    await waitFor(() => expect(screen.getByAltText("Page 1 of 1 of T")).toBeInTheDocument());
  });
});

describe("DocumentViewer defaults", () => {
  it("assumes one page when the server does not say", async () => {
    fetchMock.mockImplementation((url: string) => (url.endsWith("/open") ? json(200, { token: "t" }) : image()));
    render(<DocumentViewer documentId="d1" title="T" />);
    await openIt();
    expect(await screen.findByAltText("Page 1 of 1 of T")).toBeInTheDocument();
  });
});

describe("DocumentViewer resilience", () => {
  it("copes with an unreadable answer and a failing prefetch", async () => {
    fetchMock.mockReturnValueOnce(Promise.resolve({ ok: false, status: 500, json: () => Promise.reject(new Error("not json")) }));
    const { unmount } = render(<DocumentViewer documentId="d1" title="T" />);
    await openIt();
    expect(await screen.findByText("Couldn't open this document.")).toBeInTheDocument();
    unmount();
    fetchMock.mockReset();
    fetchMock.mockImplementation((url: string) => {
      if (url.endsWith("/open")) return json(200, { token: "t", page_count: 2 });
      if (url.includes("/pages/2")) return Promise.reject(new Error("offline"));
      return image();
    });
    render(<DocumentViewer documentId="d1" title="T" />);
    await openIt();
    expect(await screen.findByAltText("Page 1 of 2 of T")).toBeInTheDocument();
  });
});
