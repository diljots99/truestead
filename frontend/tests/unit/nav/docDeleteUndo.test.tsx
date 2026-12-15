import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

const GET = vi.fn().mockResolvedValue({ data: { links: [], evidence_count: 0, requires_confirmation: false, impact_token: "t" } });
const DELETE = vi.fn().mockResolvedValue({ error: undefined, response: { status: 204 } });
const POST = vi.fn().mockResolvedValue({ error: undefined });
vi.mock("@/lib/api/client", () => ({
  api: { GET: (...a: unknown[]) => GET(...a), DELETE: (...a: unknown[]) => DELETE(...a), POST: (...a: unknown[]) => POST(...a) },
  csrfToken: () => "t",
  newIdempotencyKey: () => "k",
}));

import { DeletionImpactDialog } from "@/components/documents/DeletionImpactDialog";
import { ToastProvider } from "@/components/ui/Toast";

describe("document delete, new design", () => {
  it("offers Undo that restores it from the bin", async () => {
    const user = userEvent.setup();
    render(
      <ToastProvider>
        <DeletionImpactDialog documentId="d1" onClose={() => {}} onDeleted={() => {}} />
      </ToastProvider>,
    );
    await user.click(await screen.findByRole("button", { name: "Move to the bin", hidden: true }));
    await user.click(await screen.findByRole("button", { name: "Undo", hidden: true }));
    expect(POST).toHaveBeenCalledWith("/document-bin/{documentId}/restore", expect.anything());
  });
});
