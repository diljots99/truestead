import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const push = vi.fn();
const api = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh, push }) }));
vi.mock("@/lib/api/client", async (original) => ({ ...(await original<typeof import("@/lib/api/client")>()), api }));
vi.mock("@/components/documents/DocumentViewer", () => ({ DocumentViewer: ({ title }: { title: string }) => <p>viewer for {title}</p> }));

import { DeletionImpactDialog } from "@/components/documents/DeletionImpactDialog";
import { DocumentDetailView } from "@/components/documents/DocumentDetailView";
import { LinkPicker } from "@/components/documents/LinkPicker";
import type { components } from "@/lib/api/schema";

type Detail = components["schemas"]["DocumentDetail"];

const TYPES = [
  { code: "receipt", label: "Receipt", group: "financial" as const, sensitive_default: false, has_expiry: false },
  { code: "identity_document", label: "Identity document", group: "personal" as const, sensitive_default: true, has_expiry: true },
];
const DOC = {
  id: "d1", original_filename: "tea.pdf", media_type: "application/pdf", size_bytes: 2048, page_count: 1,
  lifecycle: "active" as const, doc_type: null as string | null, document_date: null as string | null, issuer_name: null as string | null,
  is_sensitive: false, is_locked: false, expires_on: null, renew_by: null, tags: ["a"], notes: "n", extraction_status: "done" as const,
  is_latest_version: true, link_count: 1, uploaded_at: "2026-04-02T00:00:00Z", sha256: "a".repeat(64), details_version: 3,
  supersedes_id: null as string | null, superseded_by_id: null, versions: [{ id: "d1", document_date: null, uploaded_at: "x", is_current: true }],
  extraction: { status: "done" as const }, suggestions: [] as Array<{ field: string; value: string; confidence: string; source: string }>,
  links: [{ id: "l1", target_type: "journal_entry", target_id: "t1", label: "3 Nov: Pharmacy", is_evidence: true, state: "active" as const, locator: { page: 2, row: 4 } }],
} as unknown as Detail;

beforeEach(() => {
  for (const fn of Object.values(api)) fn.mockReset();
  refresh.mockReset();
  push.mockReset();
  api.PATCH.mockResolvedValue({ error: undefined });
  api.POST.mockResolvedValue({ error: undefined });
  api.DELETE.mockResolvedValue({ error: undefined, response: { status: 204 } });
});

describe("DocumentDetailView", () => {
  it("shows the file, its fingerprint, the needs-details prompt and linked records", () => {
    render(<DocumentDetailView doc={DOC} types={TYPES} />);
    expect(screen.getByRole("heading", { level: 1, name: "tea.pdf" })).toBeInTheDocument();
    expect(screen.getByText(/Fingerprint aaaaaaaaaaaaaaaa/)).toBeInTheDocument();
    expect(screen.getByText("This document needs details")).toBeInTheDocument();
    expect(screen.getByText("viewer for tea.pdf")).toBeInTheDocument();
    expect(screen.getByText("3 Nov: Pharmacy")).toBeInTheDocument();
    expect(screen.getByText("page 2")).toBeInTheDocument();
    expect(screen.getByText("row 4")).toBeInTheDocument();
    expect(screen.getByText("Proof")).toBeInTheDocument();
  });

  it("saves confirmed details with the version it was loaded at", async () => {
    render(<DocumentDetailView doc={DOC} types={TYPES} />);
    await userEvent.selectOptions(screen.getByLabelText("Type"), "receipt");
    await userEvent.type(screen.getByLabelText("Issuer"), "Chai Corner");
    await userEvent.clear(screen.getByLabelText(/Tags/));
    await userEvent.type(screen.getByLabelText(/Tags/), "tea, cash");
    await userEvent.click(screen.getByRole("button", { name: "Save details" }));
    expect(await screen.findByText("Details saved.")).toBeInTheDocument();
    const body = api.PATCH.mock.calls[0][1].body;
    expect(body).toMatchObject({ details_version: 3, doc_type: "receipt", issuer_name: "Chai Corner", tags: ["tea", "cash"], is_sensitive: false });
    expect(refresh).toHaveBeenCalled();
  });

  it("shows why a save failed", async () => {
    api.PATCH.mockResolvedValue({ error: { detail: "Someone else changed these details." } });
    render(<DocumentDetailView doc={DOC} types={TYPES} />);
    await userEvent.click(screen.getByRole("button", { name: "Save details" }));
    expect(await screen.findByText("Someone else changed these details.")).toBeInTheDocument();
  });

  it("accepts a suggestion only when asked, and members can't change sensitivity", async () => {
    const doc = { ...DOC, suggestions: [{ field: "doc_type", value: "receipt", confidence: "medium", source: "x" }] } as Detail;
    render(<DocumentDetailView doc={doc} types={TYPES} isOwner={false} />);
    expect(screen.getByText(/nothing is saved until you accept/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Sensitive:/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Use this" }));
    expect(api.PATCH.mock.calls[0][1].body).toMatchObject({ accept_suggestions: ["doc_type"] });
    expect(api.PATCH.mock.calls[0][1].body).not.toHaveProperty("is_sensitive");
  });

  it("lets the owner mark a document sensitive", async () => {
    render(<DocumentDetailView doc={{ ...DOC, doc_type: "receipt", is_sensitive: true }} types={TYPES} />);
    expect(screen.queryByText("This document needs details")).not.toBeInTheDocument();
    expect(screen.getByText("Sensitive")).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText(/Sensitive:/));
    await userEvent.click(screen.getByRole("button", { name: "Save details" }));
    expect(api.PATCH.mock.calls[0][1].body.is_sensitive).toBe(false);
  });

  it("unlocks a protected file, optionally remembering the password for the issuer and type", async () => {
    render(<DocumentDetailView doc={{ ...DOC, is_locked: true, doc_type: "receipt", issuer_name: "Chai Bank" }} types={TYPES} />);
    await userEvent.type(screen.getByLabelText("File password"), "pw-1");
    await userEvent.click(screen.getByLabelText(/Remember it/));
    await userEvent.click(screen.getByRole("button", { name: "Unlock to read" }));
    expect(api.POST.mock.calls[0][1].body).toEqual({ password: "pw-1", remember: { issuer_name: "Chai Bank", doc_type: "receipt", label: "Mine" } });
    await waitFor(() => expect(screen.getByLabelText("File password")).toHaveValue(""));
    expect(refresh).toHaveBeenCalled();
  });

  it("does not offer remembering without an issuer and type, and reports a wrong password", async () => {
    api.POST.mockResolvedValue({ error: { detail: "Check the password and try again." } });
    render(<DocumentDetailView doc={{ ...DOC, is_locked: true }} types={TYPES} />);
    await userEvent.type(screen.getByLabelText("File password"), "bad");
    await userEvent.click(screen.getByLabelText(/Remember it/));
    expect(screen.getByText(/Set the issuer and type below first/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Unlock to read" }));
    expect(api.POST.mock.calls[0][1].body).toEqual({ password: "bad" });
    expect(await screen.findByText("Check the password and try again.")).toBeInTheDocument();
  });

  it("hides the remember option from members", () => {
    render(<DocumentDetailView doc={{ ...DOC, is_locked: true }} types={TYPES} isOwner={false} />);
    expect(screen.queryByLabelText(/Remember it/)).not.toBeInTheDocument();
  });

  it("removes a link, and shows versions with the replace action", async () => {
    render(<DocumentDetailView doc={DOC} types={TYPES} />);
    await userEvent.click(screen.getByRole("button", { name: "Remove link" }));
    expect(api.DELETE).toHaveBeenCalledWith("/document-links/{linkId}", expect.anything());
    await userEvent.click(screen.getByRole("tab", { name: /Versions/ }));
    expect(screen.getByText("This is the only version.")).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("This replaces the document with id"), "older-1");
    await userEvent.click(screen.getByRole("button", { name: "This replaces it" }));
    expect(api.PATCH.mock.calls[0][1].body).toEqual({ details_version: 3, supersedes_id: "older-1" });
  });

  it("shows an older version and lets the owner undo the replacement", async () => {
    const doc = {
      ...DOC, is_latest_version: false, supersedes_id: "older",
      versions: [{ id: "older", document_date: "2025-04-01", uploaded_at: "x", is_current: false }, { id: "d1", document_date: null, uploaded_at: "x", is_current: true }],
    } as Detail;
    render(<DocumentDetailView doc={doc} types={TYPES} />);
    expect(screen.getByText("An older version")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("tab", { name: /Versions/ }));
    expect(screen.getByRole("link", { name: "Open" })).toHaveAttribute("href", "/documents/older");
    await userEvent.click(screen.getByRole("button", { name: /no longer replaces/ }));
    expect(api.PATCH.mock.calls[0][1].body).toEqual({ details_version: 3, supersedes_id: null });
  });

  it("explains a version-link failure", async () => {
    api.PATCH.mockResolvedValue({ error: { detail: "That would make a document replace itself." } });
    render(<DocumentDetailView doc={DOC} types={TYPES} />);
    await userEvent.click(screen.getByRole("tab", { name: /Versions/ }));
    await userEvent.type(screen.getByLabelText("This replaces the document with id"), "x");
    await userEvent.click(screen.getByRole("button", { name: "This replaces it" }));
    expect(await screen.findByText("That would make a document replace itself.")).toBeInTheDocument();
  });

  it("opens the deletion dialog and goes back to the list after deleting", async () => {
    api.GET.mockResolvedValue({ data: { requires_confirmation: false, links: [], evidence_count: 0, backup_retention_days: 90, impact_token: "t" } });
    render(<DocumentDetailView doc={DOC} types={TYPES} />);
    await userEvent.click(screen.getByRole("button", { name: "Delete" }));
    await userEvent.click(await screen.findByRole("button", { name: "Move to the bin" }));
    await waitFor(() => expect(push).toHaveBeenCalledWith("/documents"));
  });
});

describe("DeletionImpactDialog", () => {
  const heavy = {
    requires_confirmation: true, backup_retention_days: 90, impact_token: "tok", evidence_count: 1,
    links: [{ id: "l1", target_type: "journal_entry", target_id: "t", label: "3 Nov: Pharmacy", is_evidence: true, state: "active" }, { id: "l2", target_type: "person", target_id: "p", label: "", is_evidence: false, state: "active" }],
  };

  it("lists what the document supports and sends the impact token", async () => {
    api.GET.mockResolvedValue({ data: heavy });
    const onDeleted = vi.fn();
    render(<DeletionImpactDialog documentId="d1" onClose={vi.fn()} onDeleted={onDeleted} />);
    expect(await screen.findByText(/supports 2 records, 1 as proof/)).toBeInTheDocument();
    expect(screen.getByText(/source document deleted/)).toBeInTheDocument();
    expect(screen.getByText(/up to 90 days/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Delete and keep the notes" }));
    expect(api.DELETE.mock.calls[0][1].params.query).toEqual({ confirm_impact_token: "tok" });
    await waitFor(() => expect(onDeleted).toHaveBeenCalled());
  });

  it("asks to re-authenticate, and shows other refusals", async () => {
    api.GET.mockResolvedValue({ data: { ...heavy, links: [heavy.links[0]], evidence_count: 0 } });
    render(<DeletionImpactDialog documentId="d1" onClose={vi.fn()} onDeleted={vi.fn()} />);
    expect(await screen.findByText(/supports 1 record:/)).toBeInTheDocument();
    api.DELETE.mockResolvedValueOnce({ error: { code: "x" }, response: { status: 401 } });
    await userEvent.click(screen.getByRole("button", { name: "Delete and keep the notes" }));
    expect(await screen.findByText("Confirm it's you first")).toBeInTheDocument();
    api.DELETE.mockResolvedValueOnce({ error: { detail: "The links changed since you looked." }, response: { status: 409 } });
    await userEvent.click(screen.getByRole("button", { name: "Delete and keep the notes" }));
    expect(await screen.findByText("The links changed since you looked.")).toBeInTheDocument();
  });

  it("can fail to load, and can be dismissed", async () => {
    api.GET.mockResolvedValue({ error: {} });
    const onClose = vi.fn();
    render(<DeletionImpactDialog documentId="d1" onClose={onClose} onDeleted={vi.fn()} />);
    expect(await screen.findByText("Couldn't check what this affects. Try again.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Keep it" }));
    expect(onClose).toHaveBeenCalled();
  });
});

describe("LinkPicker", () => {
  it("links with a page and row, and clears the field", async () => {
    const onLinked = vi.fn();
    render(<LinkPicker documentId="d1" onLinked={onLinked} />);
    expect(screen.getByRole("button", { name: "Link document" })).toBeDisabled();
    await userEvent.selectOptions(screen.getByLabelText("What kind of record"), "statement");
    await userEvent.type(screen.getByLabelText("Record id"), " rec-1 ");
    await userEvent.type(screen.getByLabelText("Page (optional)"), "2x");
    await userEvent.type(screen.getByLabelText("Row (optional)"), "5");
    await userEvent.click(screen.getByLabelText(/proof for that record/));
    await userEvent.click(screen.getByRole("button", { name: "Link document" }));
    expect(api.POST.mock.calls[0][1].body).toEqual({ target_type: "statement", target_id: "rec-1", is_evidence: false, locator: { page: 2, row: 5 } });
    await waitFor(() => expect(onLinked).toHaveBeenCalled());
    expect(screen.getByLabelText("Record id")).toHaveValue("");
  });

  it("links without a locator, shows a refusal, and can clear", async () => {
    api.POST.mockResolvedValueOnce({ error: { detail: "No such record." } });
    render(<LinkPicker documentId="d1" onLinked={vi.fn()} />);
    await userEvent.type(screen.getByLabelText("Record id"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Link document" }));
    expect(api.POST.mock.calls[0][1].body).toEqual({ target_type: "journal_entry", target_id: "x", is_evidence: true });
    expect(await screen.findByText("No such record.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Clear" }));
    expect(screen.getByLabelText("Record id")).toHaveValue("");
  });
});

describe("DocumentDetailView fields", () => {
  it("edits notes, names a remembered password and warns when only one of issuer and type is set", async () => {
    render(<DocumentDetailView doc={{ ...DOC, is_locked: true, issuer_name: "Chai Bank", doc_type: null } as Detail} types={TYPES} />);
    await userEvent.clear(screen.getByLabelText("Notes"));
    await userEvent.type(screen.getByLabelText("Notes"), "new note");
    expect(screen.getByLabelText("Notes")).toHaveValue("new note");
    await userEvent.type(screen.getByLabelText("Document date"), "2026-04-02");
    await userEvent.type(screen.getByLabelText("Expires on"), "2027-04-02");
    await userEvent.type(screen.getByLabelText("Renew by"), "2027-03-02");
    await userEvent.click(screen.getByLabelText(/Remember it/));
    await userEvent.clear(screen.getByLabelText("Name for this password"));
    await userEvent.type(screen.getByLabelText("Name for this password"), "Spouse");
    expect(screen.getByText(/Set the issuer and type below first/)).toBeInTheDocument();
    await userEvent.selectOptions(screen.getByLabelText("Type"), "receipt");
    expect(screen.queryByText(/Set the issuer and type below first/)).not.toBeInTheDocument();
  });
});

describe("DeletionImpactDialog modal", () => {
  it("opens as a modal where the browser supports it", async () => {
    const showModal = vi.fn();
    Object.defineProperty(HTMLDialogElement.prototype, "showModal", { value: showModal, configurable: true });
    api.GET.mockResolvedValue({ data: { requires_confirmation: false, links: [], evidence_count: 0, backup_retention_days: 90, impact_token: "t" } });
    render(<DeletionImpactDialog documentId="d1" onClose={vi.fn()} onDeleted={vi.fn()} />);
    await screen.findByText(/Nothing else uses this document/, undefined, { timeout: 2000 }).catch(() => undefined);
    expect(showModal).toHaveBeenCalled();
    delete (HTMLDialogElement.prototype as { showModal?: unknown }).showModal;
  });
});
