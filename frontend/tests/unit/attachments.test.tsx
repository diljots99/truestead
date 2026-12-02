import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const POST = vi.fn();
const PUT = vi.fn();
const GET = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api: { POST: (...args: unknown[]) => POST(...args), PUT: (...args: unknown[]) => PUT(...args), GET: (...args: unknown[]) => GET(...args) },
}));

import { Attachments, fileSize, NoteEditor } from "@/components/Attachments";

const RECEIPT = {
  document_id: "d1",
  sha256: "ab",
  media_type: "application/pdf",
  size_bytes: 2048,
  original_filename: "receipt.pdf",
  is_evidence: true,
};

function pdf(name = "receipt.pdf", type = "application/pdf", size = 20) {
  const file = new File([new Uint8Array(size)], name, { type });
  return file;
}

beforeEach(() => {
  refresh.mockReset();
  POST.mockReset();
  PUT.mockReset();
  GET.mockReset();
});

describe("fileSize", () => {
  it("speaks in bytes, kilobytes and megabytes", () => {
    expect(fileSize(500)).toBe("500 B");
    expect(fileSize(2048)).toBe("2.0 KB");
    expect(fileSize(3 * 1024 * 1024)).toBe("3.0 MB");
  });
});

describe("Attachments", () => {
  it("lists attached files with a download link and an evidence label", () => {
    render(<Attachments entryId="e1" attachments={[RECEIPT, { ...RECEIPT, document_id: "d2", original_filename: "", is_evidence: false, size_bytes: undefined }]} />);
    expect(screen.getByRole("link", { name: "receipt.pdf" })).toHaveAttribute("href", "/api/v1/documents/d1/content");
    expect(screen.getByText("Evidence")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Attachment" })).toBeInTheDocument();
    expect(screen.getByText("0 B")).toBeInTheDocument();
  });

  it("says when nothing is attached", () => {
    render(<Attachments entryId="e1" attachments={[]} />);
    expect(screen.getByText("Nothing attached yet.")).toBeInTheDocument();
  });

  it("asks for a file before uploading", async () => {
    render(<Attachments entryId="e1" attachments={[]} />);
    await userEvent.click(screen.getByRole("button", { name: "Attach" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Choose a file");
    expect(POST).not.toHaveBeenCalled();
  });

  it("refuses an oversized file before sending anything", async () => {
    render(<Attachments entryId="e1" attachments={[]} />);
    const input = screen.getByLabelText("Attach a file");
    await userEvent.upload(input, pdf("big.pdf", "application/pdf", 51 * 1024 * 1024));
    await userEvent.click(screen.getByRole("button", { name: "Attach" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Files can be up to 50 MB");
    expect(POST).not.toHaveBeenCalled();
  });

  it("shows the source-deleted marker with the retained fingerprint, type and date", () => {
    render(
      <Attachments
        entryId="e1"
        attachments={[
          { ...RECEIPT, source_document_deleted: true, marker: { sha256: "abcdef0123456789ff", doc_type: "receipt", document_date: "2026-04-02" } },
          { ...RECEIPT, document_id: "d3", source_document_deleted: true, marker: { sha256: "1234567890abcdef", doc_type: null, document_date: null } },
          { ...RECEIPT, document_id: "d4", source_document_deleted: true, marker: null },
        ]}
      />,
    );
    expect(screen.getByText(/fingerprint abcdef012345….*receipt, 2 Apr 2026/)).toBeInTheDocument();
    expect(screen.getByText(/type not set, Date not set/)).toBeInTheDocument();
    expect(screen.getAllByText(/Source document deleted/)).toHaveLength(3);
    expect(screen.queryByRole("link", { name: "receipt.pdf" })).not.toBeInTheDocument();
  });

  it("finds and links a document that is already in the vault", async () => {
    GET.mockResolvedValue({ data: { results: [{ id: "v1", original_filename: "old.pdf" }, { id: "v2", original_filename: "" }] } });
    POST.mockResolvedValue({});
    render(<Attachments entryId="e1" attachments={[]} />);
    await userEvent.type(screen.getByLabelText("Or link a document you already have"), "chai");
    await userEvent.click(screen.getByRole("button", { name: "Find documents" }));
    expect(GET.mock.calls[0][1].params.query).toEqual({ q: "chai" });
    expect(await screen.findByText("old.pdf")).toBeInTheDocument();
    await userEvent.click(screen.getAllByRole("button", { name: "Link to this entry" })[0]);
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(POST.mock.calls[0][1].body).toEqual({ target_type: "journal_entry", target_id: "e1", is_evidence: true });
    expect(POST.mock.calls[0][1].params.path.documentId).toBe("v1");
  });

  it("says when nothing matches, lists everything for an empty search, and reports failures", async () => {
    GET.mockResolvedValueOnce({ data: { results: [] } });
    render(<Attachments entryId="e1" attachments={[]} />);
    await userEvent.click(screen.getByRole("button", { name: "Find documents" }));
    expect(GET.mock.calls[0][1].params.query).toEqual({});
    expect(await screen.findByText("No documents match.")).toBeInTheDocument();
    GET.mockResolvedValueOnce({ error: {} });
    await userEvent.click(screen.getByRole("button", { name: "Find documents" }));
    expect(await screen.findByText("Couldn't search your documents.")).toBeInTheDocument();
    GET.mockResolvedValueOnce({ data: { results: [{ id: "v1", original_filename: "a.pdf" }] } });
    POST.mockResolvedValueOnce({ error: { detail: "No such record." } });
    await userEvent.click(screen.getByRole("button", { name: "Find documents" }));
    await userEvent.click(await screen.findByRole("button", { name: "Link to this entry" }));
    expect(await screen.findByText("No such record.")).toBeInTheDocument();
    expect(refresh).not.toHaveBeenCalled();
    GET.mockResolvedValueOnce({});
  });

  it("uploads with an idempotency key and refreshes, noting a file it already had", async () => {
    POST.mockResolvedValue({ data: { ...RECEIPT, deduplicated: true } });
    render(<Attachments entryId="e1" attachments={[]} />);
    await userEvent.upload(screen.getByLabelText("Attach a file"), pdf());
    await userEvent.click(screen.getByLabelText("This is the receipt or bill"));
    await userEvent.click(screen.getByRole("button", { name: "Attach" }));
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    const [path, options] = POST.mock.calls[0];
    expect(path).toBe("/entries/{entryId}/attachments");
    expect(options.params.path.entryId).toBe("e1");
    expect(options.params.header["Idempotency-Key"]).toMatch(/[0-9a-f-]{36}/);
    const sent = options.bodySerializer() as FormData;
    expect(sent.get("is_evidence")).toBe("true");
    expect(sent.has("file")).toBe(true);
    expect(screen.getByText(/existing copy is linked/)).toBeInTheDocument();
  });

  it("shows the server's explanation and keeps the same key for a retry", async () => {
    POST.mockResolvedValueOnce({ error: { detail: "Attach a PDF, JPEG, PNG or HEIC file." } });
    POST.mockResolvedValueOnce({});
    render(<Attachments entryId="e1" attachments={[]} />);
    await userEvent.upload(screen.getByLabelText("Attach a file"), pdf());
    await userEvent.click(screen.getByRole("button", { name: "Attach" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Attach a PDF");
    await userEvent.click(screen.getByRole("button", { name: "Attach" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't attach this.");
    expect(POST.mock.calls[0][1].params.header["Idempotency-Key"]).toBe(
      POST.mock.calls[1][1].params.header["Idempotency-Key"],
    );
    expect(refresh).not.toHaveBeenCalled();
  });
});

describe("NoteEditor", () => {
  it("saves a changed note and confirms it", async () => {
    PUT.mockResolvedValue({ data: { version: 2 } });
    render(<NoteEditor entryId="e1" note="old" />);
    const save = screen.getByRole("button", { name: "Save note" });
    expect(save).toBeDisabled();
    await userEvent.clear(screen.getByLabelText("Note for this entry"));
    await userEvent.type(screen.getByLabelText("Note for this entry"), "for mum's medicines");
    await userEvent.click(save);
    await waitFor(() => expect(refresh).toHaveBeenCalled());
    expect(PUT.mock.calls[0][0]).toBe("/entries/{entryId}/notes");
    expect(PUT.mock.calls[0][1].body).toEqual({ text: "for mum's medicines" });
    expect(screen.getByRole("status")).toHaveTextContent("Note saved.");
  });

  it("starts empty when there is no note and reports a failed save", async () => {
    PUT.mockResolvedValueOnce({ error: { detail: "Too long." } });
    PUT.mockResolvedValueOnce({ error: {} });
    render(<NoteEditor entryId="e1" note={null} />);
    await userEvent.type(screen.getByLabelText("Note for this entry"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Save note" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Too long.");
    await userEvent.click(screen.getByRole("button", { name: "Save note" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Couldn't save the note");
    expect(refresh).not.toHaveBeenCalled();
  });
});

describe("Attachments, link existing: empty answers", () => {
  it("treats an answer with no results list as no matches", async () => {
    GET.mockResolvedValue({ data: {} });
    render(<Attachments entryId="e1" attachments={[]} />);
    await userEvent.click(screen.getByRole("button", { name: "Find documents" }));
    expect(await screen.findByText("No documents match.")).toBeInTheDocument();
  });
});
