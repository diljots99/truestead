"use client";

import { useState } from "react";

import { f05 } from "@/lib/f05";

/** Whether high-confidence matches are applied by themselves or always wait for you (FR-004). */
export function CategorisationSettings({ autoApply }: { autoApply: boolean }) {
  const [on, setOn] = useState(autoApply);
  const [message, setMessage] = useState("");

  async function change(next: boolean) {
    const result = await f05("PUT", "/categorisation/settings", { auto_apply_high: next });
    if (result.ok) {
      setOn(next);
      setMessage(next ? "Confident matches are applied for you." : "Every match now waits in your review queue.");
    } else setMessage(result.message);
  }

  return (
    <div className="space-y-2">
      <label className="flex items-center gap-3">
        <input type="checkbox" role="switch" checked={on} onChange={(e) => void change(e.target.checked)} className="size-4" />
        Apply confident matches automatically
      </label>
      <p role="status" className="text-sm text-fg-secondary">
        {message}
      </p>
    </div>
  );
}
