import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const push = vi.fn();
const api = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push }) }));
vi.mock("@/lib/api/client", async (original) => ({
  ...(await original<typeof import("@/lib/api/client")>()),
  api,
}));
vi.mock("@/components/documents/DocumentViewer", () => ({ DocumentViewer: () => null }));

import { DeletionImpactDialog } from "@/components/documents/DeletionImpactDialog";
import { DocumentDetailView } from "@/components/documents/DocumentDetailView";
import { UploadDropzone } from "@/components/documents/UploadDropzone";
import { VaultSettings } from "@/components/documents/VaultSettings";

const fetchMock = vi.fn();
beforeEach(() => {
  for (const fn of Object.values(api)) fn.mockReset();
  refresh.mockReset();
  push.mockReset();
  fetchMock.mockReset();
  vi.stubGlobal("fetch", fetchMock);
});
afterEach(() => vi.unstubAllGlobals());

const doc = {
  id: "d1",
  original_filename: "",
  media_type: "application/pdf",
  size_bytes: 10,
  page_count: 1,
  lifecycle: "active",
  doc_type: null,
  document_date: null,
  issuer_name: null,
  is_sensitive: false,
  is_locked: false,
  expires_on: null,
  renew_by: null,
  tags: undefined,
  notes: null,
  extraction_status: "done",
  is_latest_version: true,
  link_count: 0,
  uploaded_at: "2026-04-02T00:00:00Z",
  sha256: "a".repeat(64),
  details_version: 1,
  supersedes_id: null,
  superseded_by_id: null,
  versions: [{ id: "d1", document_date: null, uploaded_at: "x", is_current: true }],
  extraction: { status: "done" },
  suggestions: [],
  links: undefined,
} as never;

describe("detail view with sparse data", () => {
  it("copes with no name, no tags, no notes and no links", () => {
    render(<DocumentDetailView doc={doc} types={[]} />);
    expect(screen.getByRole("heading", { level: 1, name: "Document" })).toBeInTheDocument();
    expect(screen.getByText("Not linked to any record yet.")).toBeInTheDocument();
  });

  it("shows a link by its type, without page, row or proof, and a newer and an older version", async () => {
    const full = {
      ...(doc as object),
      original_filename: "a.pdf",
      links: [
        {
          id: "l1",
          target_type: "person",
          target_id: "p",
          label: "",
          is_evidence: false,
          state: "active",
          locator: {},
        },
      ],
      versions: [
        { id: "d1", document_date: null, uploaded_at: "x", is_current: false },
        { id: "d2", document_date: "2026-01-02", uploaded_at: "x", is_current: true },
      ],
    } as never;
    render(<DocumentDetailView doc={full} types={[]} />);
    expect(screen.getByText("person")).toBeInTheDocument();
    expect(screen.queryByText("Proof")).toBeNull();
    await userEvent.click(screen.getByRole("tab", { name: /Versions/ }));
    expect(screen.getByText(/newest/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute("href", "/documents/d2");
  });

  it("deletes through the dialog, then goes back to the library", async () => {
    api.GET.mockResolvedValue({
      data: {
        requires_confirmation: false,
        backup_retention_days: 90,
        impact_token: "t",
        evidence_count: 0,
        links: [],
      },
    });
    api.DELETE.mockResolvedValue({ error: undefined, response: { status: 204 } });
    render(
      <DocumentDetailView
        doc={{ ...(doc as object), original_filename: "a.pdf", links: [] } as never}
        types={[]}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: /Delete/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Move to the bin", hidden: true }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/documents"));
  });

  it("closes the delete dialog without deleting", async () => {
    api.GET.mockResolvedValue({ error: {} });
    render(
      <DocumentDetailView
        doc={{ ...(doc as object), original_filename: "a.pdf", links: [] } as never}
        types={[]}
      />,
    );
    await userEvent.click(screen.getByRole("button", { name: /Delete/ }));
    await userEvent.click(await screen.findByRole("button", { name: "Keep it", hidden: true }));
    await waitFor(() => expect(screen.queryByRole("button", { name: "Keep it", hidden: true })).toBeNull());
  });
});

describe("dialog opened again", () => {
  it("leaves an open dialog open when the document changes", async () => {
    api.GET.mockResolvedValue({ error: {} });
    const { rerender } = render(
      <DeletionImpactDialog documentId="d1" onClose={vi.fn()} onDeleted={vi.fn()} />,
    );
    await screen.findByText("Couldn't check what this affects. Try again.");
    rerender(<DeletionImpactDialog documentId="d2" onClose={vi.fn()} onDeleted={vi.fn()} />);
    await waitFor(() => expect(api.GET).toHaveBeenCalledTimes(2));
  });
});

describe("vault settings dates", () => {
  it("falls back to the start time when a backup or restore test has not finished", () => {
    const run = { status: "running", started_at: "2026-11-01T00:00:00Z", finished_at: null };
    const health = {
      documents: 1,
      quarantined: 0,
      needs_details: 0,
      alerts: [],
      integrity: {},
      last_backup: run,
      last_restore_test: run,
      storage_bytes: 1,
    };
    render(<VaultSettings health={health as never} saved={[]} />);
    expect(screen.getAllByText(/running, /)).toHaveLength(2);
  });
});

describe("upload corners", () => {
  const file = new File([new Uint8Array(10)], "a.pdf", { type: "application/pdf" });

  it("says the plain refusal when the answer is not JSON", async () => {
    fetchMock.mockReturnValueOnce(
      Promise.resolve({ ok: false, status: 400, json: () => Promise.reject(new Error("x")) }),
    );
    render(<UploadDropzone />);
    await userEvent.upload(document.getElementById("vault-files") as HTMLInputElement, file, {
      applyAccept: false,
    });
    expect(await screen.findByText("That file couldn't be stored.")).toBeInTheDocument();
  });

  it("ignores a change with no files", () => {
    render(<UploadDropzone />);
    const input = document.getElementById("vault-files") as HTMLInputElement;
    Object.defineProperty(input, "files", { value: null, configurable: true });
    fireEvent.change(input);
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("does nothing when dragged over or dropped on while disabled", () => {
    render(<UploadDropzone disabled />);
    const zone = screen.getByText(/Drag files here/).parentElement as HTMLElement;
    fireEvent.dragOver(zone);
    expect(screen.getByText(/Drag files here/)).toBeInTheDocument();
    fireEvent.drop(zone, { dataTransfer: { files: [file] } });
    expect(fetchMock).not.toHaveBeenCalled();
  });
});
