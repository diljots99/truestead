import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { UploadDropzone } from "@/components/documents/UploadDropzone";

const fetchMock = vi.fn();
beforeEach(() => {
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const reply = (status: number, body: object) =>
  Promise.resolve({ ok: status < 400, status, json: () => Promise.resolve(body) });
const file = (name: string, size = 10) => new File([new Uint8Array(size)], name, { type: "application/pdf" });

describe("UploadDropzone", () => {
  it("stores a file and links to it", async () => {
    fetchMock.mockReturnValue(reply(201, { deduplicated: false, document: { id: "d1" } }));
    const onStored = vi.fn();
    render(<UploadDropzone onStored={onStored} />);
    await userEvent.upload(document.getElementById("vault-files") as HTMLInputElement, file("a.pdf"), { applyAccept: false });
    expect(await screen.findByText("Stored")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute("href", "/documents/d1");
    expect(onStored).toHaveBeenCalled();
  });

  it("says when a file is already in the vault", async () => {
    fetchMock.mockReturnValue(reply(200, { deduplicated: true, document: { id: "d1" } }));
    render(<UploadDropzone />);
    await userEvent.upload(document.getElementById("vault-files") as HTMLInputElement, file("a.pdf"));
    expect(await screen.findByText("Already in your vault")).toBeInTheDocument();
  });

  it("shows a refusal with its reason and offers a retry that works", async () => {
    fetchMock
      .mockReturnValueOnce(reply(415, { code: "unsupported_media_type", detail: "That is a program." }))
      .mockReturnValueOnce(reply(201, { deduplicated: false, document: { id: "d2" } }));
    render(<UploadDropzone />);
    await userEvent.upload(document.getElementById("vault-files") as HTMLInputElement, file("a.exe"));
    expect(await screen.findByText("That is a program.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(await screen.findByText("Stored")).toBeInTheDocument();
  });

  it("marks quarantined files and a scanner outage", async () => {
    fetchMock
      .mockReturnValueOnce(reply(422, { code: "file_quarantined", detail: "Blocked." }))
      .mockReturnValueOnce(reply(503, { code: "scanner_unavailable" }))
      .mockRejectedValueOnce(new Error("offline"));
    render(<UploadDropzone />);
    await userEvent.upload(document.getElementById("vault-files") as HTMLInputElement, [file("a.pdf"), file("b.pdf"), file("c.pdf")]);
    expect(await screen.findByText("Blocked: unsafe file")).toBeInTheDocument();
    expect(await screen.findByText(/can't be checked right now/)).toBeInTheDocument();
    expect(await screen.findByText("Check your connection and try again.")).toBeInTheDocument();
  });

  it("refuses empty and oversized files before sending anything", async () => {
    render(<UploadDropzone />);
    const input = document.getElementById("vault-files") as HTMLInputElement;
    await userEvent.upload(input, file("empty.pdf", 0));
    expect(await screen.findByText("That file is empty.")).toBeInTheDocument();
    const big = file("big.pdf", 1);
    Object.defineProperty(big, "size", { value: 60 * 1024 * 1024 });
    await userEvent.upload(input, big);
    expect(await screen.findByText(/Files can be up to 50 MB/)).toBeInTheDocument();
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("sends at most four at a time and adds at most fifty", async () => {
    let active = 0;
    let peak = 0;
    fetchMock.mockImplementation(async () => {
      active++;
      peak = Math.max(peak, active);
      await new Promise((r) => setTimeout(r, 5));
      active--;
      return { ok: true, status: 201, json: () => Promise.resolve({ deduplicated: false, document: { id: "x" } }) };
    });
    render(<UploadDropzone />);
    const many = Array.from({ length: 52 }, (_, i) => file(`f${i}.pdf`));
    await userEvent.upload(document.getElementById("vault-files") as HTMLInputElement, many);
    await waitFor(() => expect(screen.getAllByText("Stored")).toHaveLength(50), { timeout: 4000 });
    expect(peak).toBeLessThanOrEqual(4);
    expect(screen.getByText(/Only the first 50 files/)).toBeInTheDocument();
  });

  it("is disabled with a reason, and drag-over says where to drop", async () => {
    const { rerender } = render(<UploadDropzone disabled />);
    expect(screen.getByRole("button", { name: "Choose files" })).toBeDisabled();
    expect(screen.getByText("Only the owner can add documents.")).toBeInTheDocument();
    rerender(<UploadDropzone />);
    const area = screen.getByText(/Drag files here/).parentElement as HTMLElement;
    const { fireEvent } = await import("@testing-library/react");
    fireEvent.dragOver(area);
    expect(screen.getByText("Drop to add")).toBeInTheDocument();
    fireEvent.dragLeave(area);
    fireEvent.drop(area, { dataTransfer: { files: [] } });
    expect(screen.queryByText("Drop to add")).not.toBeInTheDocument();
  });
});

describe("UploadDropzone button", () => {
  it("opens the file chooser from the button", async () => {
    render(<UploadDropzone />);
    const input = document.getElementById("vault-files") as HTMLInputElement;
    const click = vi.spyOn(input, "click");
    await userEvent.click(screen.getByRole("button", { name: "Choose files" }));
    expect(click).toHaveBeenCalled();
  });
});
