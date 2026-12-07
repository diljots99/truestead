"use client";

import { useState } from "react";

import { DisposalPreviewPanel } from "@/components/assets/DisposalPreviewPanel";
import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";
import type { DisposalPreview } from "@/lib/assets";
import { useSend } from "@/lib/useSend";

const TYPES: Record<string, string> = {
  sold: "Sold",
  gifted: "Gifted",
  written_off: "Written off",
  returned: "Returned",
  replaced: "Replaced",
};

/** Close an asset: see both figures first, then confirm. */
export function DisposalForm({ assetId }: { assetId: string }) {
  const { send, problem } = useSend();
  const [type, setType] = useState("sold");
  const [proceeds, setProceeds] = useState("");
  const [preview, setPreview] = useState<DisposalPreview | null>(null);
  const [error, setError] = useState<string | null>(null);

  const body = { type, proceeds: proceeds || undefined };

  async function show() {
    setError(null);
    const response = await fetch(`/api/v1/assets/${assetId}/disposal-preview`, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken(),
        "Idempotency-Key": crypto.randomUUID(),
      },
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      setPreview(null);
      setError("Couldn't work out the figures. Check the amount and try again.");
      return;
    }
    setPreview((await response.json()) as DisposalPreview);
  }

  return (
    <div className="max-w-reading space-y-3">
      <label className="block">
        <span className="text-sm">What happened to it</span>
        <select className={FIELD} value={type} onChange={(e) => setType(e.target.value)}>
          {Object.entries(TYPES).map(([id, label]) => (
            <option key={id} value={id}>
              {label}
            </option>
          ))}
        </select>
      </label>
      {type === "sold" || type === "returned" ? (
        <label className="block">
          <span className="text-sm">Money you got, in rupees</span>
          <input className={FIELD} inputMode="decimal" value={proceeds} onChange={(e) => setProceeds(e.target.value)} />
        </label>
      ) : null}
      <button type="button" className={BUTTON_SECONDARY} onClick={() => void show()}>
        Show the figures
      </button>
      {error || problem ? (
        <Alert tone="danger" title="That didn't work" live>
          {error ?? problem}
        </Alert>
      ) : null}
      {preview ? (
        <>
          <DisposalPreviewPanel preview={preview} />
          <button type="button" className={BUTTON_PRIMARY} onClick={() => void send("POST", `/assets/${assetId}/disposal`, body)}>
            Close this asset
          </button>
        </>
      ) : null}
    </div>
  );
}
