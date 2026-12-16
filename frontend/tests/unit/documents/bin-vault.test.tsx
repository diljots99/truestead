import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

const refresh = vi.fn();
const api = vi.hoisted(() => ({ GET: vi.fn(), POST: vi.fn(), DELETE: vi.fn() }));
vi.mock("next/navigation", () => ({ useRouter: () => ({ refresh }) }));
vi.mock("@/lib/api/client", async (original) => ({ ...(await original<typeof import("@/lib/api/client")>()), api }));

import { DocumentBin } from "@/components/documents/DocumentBin";
import { VaultSettings } from "@/components/documents/VaultSettings";

const ROW = {
  id: "d1", original_filename: "old.pdf", media_type: "application/pdf", size_bytes: 1, lifecycle: "in_bin" as const,
  is_sensitive: false, is_locked: false, extraction_status: "done" as const, uploaded_at: "x", purge_after: "2026-12-30T00:00:00Z",
};

beforeEach(() => {
  for (const fn of Object.values(api)) fn.mockReset();
  refresh.mockReset();
  api.POST.mockResolvedValue({ error: undefined });
  api.DELETE.mockResolvedValue({ error: undefined, response: { status: 204 } });
});

describe("DocumentBin", () => {
  it("says when the bin is empty", () => {
    render(<DocumentBin rows={[]} />);
    expect(screen.getByText("The bin is empty.")).toBeInTheDocument();
  });

  it("restores a document and refreshes", async () => {
    render(<DocumentBin rows={[ROW]} />);
    expect(screen.getByText(/Removed for good on 30 Dec 2026/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Restore" }));
    expect(api.POST).toHaveBeenCalled();
    expect(refresh).toHaveBeenCalled();
  });

  it("explains a failed restore", async () => {
    api.POST.mockResolvedValue({ error: { detail: "No such document in the bin." } });
    render(<DocumentBin rows={[ROW]} />);
    await userEvent.click(screen.getByRole("button", { name: "Restore" }));
    expect(await screen.findByText("No such document in the bin.")).toBeInTheDocument();
  });

  it("warns about backups before deleting for good, and can be cancelled", async () => {
    render(<DocumentBin rows={[ROW]} />);
    await userEvent.click(screen.getByRole("button", { name: "Delete permanently" }));
    expect(screen.getByText(/up to 90 days/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Keep it in the bin" }));
    expect(screen.queryByText(/This can't be undone/)).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Delete permanently" }));
    await userEvent.click(screen.getByRole("button", { name: "I understand, delete it now" }));
    expect(api.DELETE.mock.calls[0][1].params.query).toEqual({ acknowledge_backup_retention: true });
    expect(refresh).toHaveBeenCalled();
  });

  it("asks to confirm identity when permanent deletion needs it, and shows other errors", async () => {
    render(<DocumentBin rows={[ROW]} />);
    api.DELETE.mockResolvedValueOnce({ error: {}, response: { status: 401 } });
    await userEvent.click(screen.getByRole("button", { name: "Delete permanently" }));
    await userEvent.click(screen.getByRole("button", { name: "I understand, delete it now" }));
    expect(await screen.findByText(/Confirm it's you first/)).toBeInTheDocument();
    api.DELETE.mockResolvedValueOnce({ error: { detail: "Nope." }, response: { status: 422 } });
    await userEvent.click(screen.getByRole("button", { name: "I understand, delete it now" }));
    expect(await screen.findByText("Nope.")).toBeInTheDocument();
  });
});

const HEALTH = {
  documents: 12, locked: 1, quarantined: 2, needs_details: 3, alerts: [] as Array<{ code: string; message: string }>,
  last_backup: { status: "succeeded" as const, started_at: "2026-12-01T01:00:00Z", finished_at: "2026-12-01T01:05:00Z", failures: 0 },
  last_restore_test: null, integrity: { failures: 0, oldest_check_at: null },
};
const SAVED = [{ id: "p1", issuer_name: "chai bank", doc_type: "bank_statement", label: "Mine", created_at: "x" }];

describe("VaultSettings", () => {
  it("shows health, saved passwords without any password, and removes one", async () => {
    render(<VaultSettings health={HEALTH} saved={SAVED} />);
    expect(screen.getByText("Everything looks fine")).toBeInTheDocument();
    expect(screen.getByText("12")).toBeInTheDocument();
    expect(screen.getByText(/succeeded, /)).toBeInTheDocument();
    expect(screen.getAllByText("Never").length).toBeGreaterThan(0);
    expect(screen.getByText("Mine · chai bank · bank_statement")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Remove" }));
    expect(api.DELETE).toHaveBeenCalledWith("/file-passwords/{passwordId}", expect.anything());
    expect(refresh).toHaveBeenCalled();
  });

  it("shows alerts, an empty saved list, and a missing last backup", () => {
    render(<VaultSettings health={{ ...HEALTH, last_backup: null, alerts: [{ code: "backup_stale", message: "No successful backup in the last 36 hours." }] }} saved={[]} />);
    expect(screen.getByText("This needs attention")).toBeInTheDocument();
    expect(screen.getByText("No saved passwords.")).toBeInTheDocument();
  });

  it("copes with health that could not be loaded", () => {
    render(<VaultSettings health={null} saved={[]} />);
    expect(screen.getByText("Loading…")).toBeInTheDocument();
  });

  it("prepares an export and links to the archive for ten minutes", async () => {
    api.POST.mockResolvedValue({ data: { token: "tok", document_count: 3, approx_bytes: 3 * 1024 * 1024 }, error: undefined, response: { status: 200 } });
    render(<VaultSettings health={HEALTH} saved={[]} />);
    await userEvent.click(screen.getByRole("button", { name: "Prepare the export" }));
    expect(await screen.findByText(/3 documents, about 3.0 MB/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Download the archive" })).toHaveAttribute("href", "/api/v1/document-exports/tok");
    await userEvent.click(screen.getByRole("button", { name: "Refresh" }));
    expect(refresh).toHaveBeenCalled();
  });

  it("asks to re-authenticate before an export, and reports other failures", async () => {
    render(<VaultSettings health={HEALTH} saved={[]} />);
    api.POST.mockResolvedValueOnce({ error: {}, response: { status: 401 } });
    await userEvent.click(screen.getByRole("button", { name: "Prepare the export" }));
    expect(await screen.findByText(/Confirm it's you first/)).toBeInTheDocument();
    api.POST.mockResolvedValueOnce({ error: { detail: "Only the owner can do this." }, response: { status: 403 } });
    await userEvent.click(screen.getByRole("button", { name: "Prepare the export" }));
    expect(await screen.findByText("Only the owner can do this.")).toBeInTheDocument();
  });
});

describe("VaultSettings details", () => {
  it("falls back to the start time and a zero failure count", () => {
    const health = {
      ...HEALTH,
      last_backup: { status: "failed" as const, started_at: "2026-12-01T01:00:00Z", finished_at: null, failures: 0 },
      last_restore_test: { status: "succeeded" as const, started_at: "2026-11-01T01:00:00Z", finished_at: "2026-11-01T02:00:00Z", failures: 0 },
      integrity: {},
    };
    render(<VaultSettings health={health as never} saved={[]} />);
    expect(screen.getByText(/failed, /)).toBeInTheDocument();
    expect(screen.getByText(/succeeded, 1 Nov 2026/)).toBeInTheDocument();
    expect(screen.getByText("0")).toBeInTheDocument();
  });
});

describe("DocumentBin names", () => {
  it("names an unnamed document", () => {
    render(<DocumentBin rows={[{ ...ROW, original_filename: "" }]} />);
    expect(screen.getByText("Document")).toBeInTheDocument();
  });
});

describe("VaultSettings without times", () => {
  it("says Never when a run has no recorded time", () => {
    render(<VaultSettings health={{ ...HEALTH, last_backup: { status: "running" as const, failures: 0 } } as never} saved={[]} />);
    expect(screen.getByText("running, Never")).toBeInTheDocument();
  });
});

describe("VaultSettings in the new design", () => {
  it("shows the three tiles, details, saved passwords and export, and refreshes", async () => {
    render(<VaultSettings newDesign health={HEALTH} saved={SAVED} />);
    expect(screen.getByRole("region", { name: "State" })).toHaveTextContent("Everything looks fine");
    expect(screen.getByRole("region", { name: "Documents" })).toHaveTextContent("12");
    expect(screen.getByRole("region", { name: "Last checked" })).toHaveTextContent("Just now");
    expect(screen.getByRole("region", { name: "Details" })).toHaveTextContent(/succeeded, /);
    expect(screen.getByRole("region", { name: "Saved file passwords" })).toHaveTextContent("Mine · chai bank");
    expect(screen.getByRole("button", { name: "Prepare the export" })).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Refresh" }));
    expect(refresh).toHaveBeenCalled();
  });

  it("says when something needs attention", () => {
    render(<VaultSettings newDesign health={{ ...HEALTH, integrity: {}, alerts: [{ code: "backup_failed", message: "The latest backup failed." }] } as never} saved={[]} />);
    expect(screen.getByRole("region", { name: "State" })).toHaveTextContent("Needs attention");
    expect(screen.getByText("The latest backup failed.")).toBeInTheDocument();
  });

  it("says Unknown when health could not be loaded", () => {
    render(<VaultSettings newDesign health={null} saved={[]} />);
    expect(screen.getByRole("region", { name: "State" })).toHaveTextContent("Unknown");
    expect(screen.queryByRole("region", { name: "Details" })).toBeNull();
  });
});
