import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/components/documents/UploadDropzone", () => ({
  UploadDropzone: ({ disabled, onStored }: { disabled: boolean; onStored: () => void }) => (
    <button type="button" disabled={disabled} onClick={onStored}>
      mock upload
    </button>
  ),
}));

import { DocumentLibrary } from "@/components/documents/DocumentLibrary";

const TYPES = [{ code: "receipt", label: "Receipt", group: "financial" as const, sensitive_default: false, has_expiry: false }];
const ROW = {
  id: "d1", original_filename: "tea.pdf", media_type: "application/pdf", size_bytes: 2048, page_count: 1,
  lifecycle: "active" as const, doc_type: "receipt", document_date: "2026-04-02", issuer_name: null,
  is_sensitive: true, is_locked: true, tags: [], extraction_status: "done" as const, is_latest_version: true,
  link_count: 0, uploaded_at: "2026-04-02T00:00:00Z", snippets: [{ text: "chai and samosa", ranges: [{ start: 0, end: 4 }] }],
};
const base = { rows: [], next: null, types: TYPES, alerts: [], params: {} };

beforeEach(() => refresh.mockReset());

describe("DocumentLibrary", () => {
  it("welcomes an empty vault", () => {
    render(<DocumentLibrary {...base} />);
    expect(screen.getByText(/Nothing here yet/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Bin" })).toHaveAttribute("href", "/documents/bin");
  });

  it("explains an empty search and keeps the typed words and filters", () => {
    render(<DocumentLibrary {...base} params={{ q: "چائے", doc_type: "receipt", needs_details: "true" }} />);
    expect(screen.getByText(/No documents match/)).toBeInTheDocument();
    expect(screen.getByLabelText("Search your documents")).toHaveValue("چائے");
    expect(screen.getByLabelText("Search your documents")).toHaveAttribute("dir", "auto");
    expect(screen.getByLabelText("Needs details")).toBeChecked();
    expect(screen.getByLabelText("Type")).toHaveValue("receipt");
  });

  it("lists documents with type, date, status, flags and snippets", () => {
    render(<DocumentLibrary {...base} rows={[ROW, { ...ROW, id: "d2", original_filename: "", doc_type: null, document_date: null, is_sensitive: false, is_locked: false, snippets: undefined, snippets_withheld: true }]} />);
    expect(screen.getByRole("link", { name: "tea.pdf" })).toHaveAttribute("href", "/documents/d1");
    expect(screen.getAllByText("Receipt").length).toBeGreaterThan(1); // the filter option and the row
    expect(screen.getByText("2 Apr 2026")).toBeInTheDocument();
    expect(screen.getAllByText("Sensitive").length).toBeGreaterThan(1);
    expect(screen.getAllByText("Password protected").length).toBeGreaterThan(0);
    expect(screen.getByText("Type not set")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Document" })).toBeInTheDocument();
    expect(screen.getByText(/Confirm it's you to see where/)).toBeInTheDocument();
    expect(document.querySelector("mark")?.textContent).toBe("chai");
  });

  it("falls back to the raw type code when it is unknown to the list", () => {
    render(<DocumentLibrary {...base} rows={[{ ...ROW, doc_type: "mystery", snippets: [] }]} />);
    expect(screen.getByText("mystery")).toBeInTheDocument();
  });

  it("links to the next page, carrying the search", () => {
    render(<DocumentLibrary {...base} rows={[ROW]} next="abc" params={{ q: "tea" }} />);
    expect(screen.getByRole("link", { name: "Show more" })).toHaveAttribute("href", "/documents?q=tea&cursor=abc");
  });

  it("shows attention banners and load failures", () => {
    render(<DocumentLibrary {...base} alerts={[{ code: "backup_stale", message: "No successful backup in the last 36 hours." }]} failed />);
    expect(screen.getByText("The vault needs attention")).toBeInTheDocument();
    expect(screen.getByText("No successful backup in the last 36 hours.")).toBeInTheDocument();
    expect(screen.getByText("Couldn't load documents")).toBeInTheDocument();
  });

  it("refreshes the list after an upload and disables adding for a member", async () => {
    const { rerender } = render(<DocumentLibrary {...base} />);
    await userEvent.click(screen.getByRole("button", { name: "mock upload" }));
    expect(refresh).toHaveBeenCalled();
    rerender(<DocumentLibrary {...base} canAdd={false} />);
    expect(screen.getByRole("button", { name: "mock upload" })).toBeDisabled();
  });

  it("offers a way back to the unfiltered list", () => {
    render(<DocumentLibrary {...base} params={{ tag: "tea" }} />);
    expect(screen.getByRole("link", { name: "Clear" })).toHaveAttribute("href", "/documents");
    expect(screen.getByRole("link", { name: "Needs details" })).toHaveAttribute("href", "/documents?needs_details=true");
  });
});

describe("DocumentLibrary paging", () => {
  it("leaves empty filters out of the next-page link", () => {
    render(<DocumentLibrary {...base} rows={[ROW]} next="n1" params={{ q: "", tag: "tea", doc_type: undefined }} />);
    expect(screen.getByRole("link", { name: "Show more" })).toHaveAttribute("href", "/documents?tag=tea&cursor=n1");
  });
});
