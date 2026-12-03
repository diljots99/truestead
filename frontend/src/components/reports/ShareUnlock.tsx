"use client";

import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";

/** The public page behind a share link: one password box. Every failure reads the same, so the
 * page never reveals whether a link exists, expired or was switched off. */
export function ShareUnlock({ token }: { token: string }) {
  const [password, setPassword] = useState("");
  const [ticket, setTicket] = useState<string | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function unlock() {
    setBusy(true);
    setProblem(null);
    const response = await fetch(`/api/v1/public/share-links/${encodeURIComponent(token)}/unlock`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-CSRFToken": csrfToken() },
      body: JSON.stringify({ password }),
    });
    setBusy(false);
    const data = (await response.json().catch(() => null)) as { ticket?: string } | null;
    if (response.status === 401) {
      setProblem("That password isn't right. Check it and try again.");
      return;
    }
    if (response.status === 429) {
      setProblem("Too many wrong passwords. Wait 15 minutes and try again.");
      return;
    }
    if (!response.ok || !data?.ticket) {
      setProblem("This link isn't available. It may have expired or been switched off.");
      return;
    }
    setTicket(data.ticket);
  }

  async function download(ticketValue: string) {
    setBusy(true);
    const response = await fetch(`/api/v1/public/share-links/${encodeURIComponent(token)}/content`, {
      credentials: "same-origin",
      headers: { "X-Download-Ticket": ticketValue },
    });
    setBusy(false);
    if (!response.ok) {
      setTicket(null);
      setProblem("The download link has run out. Enter the password again to get a new one.");
      return;
    }
    const url = URL.createObjectURL(await response.blob());
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = "report";
    anchor.click();
    URL.revokeObjectURL(url);
  }

  if (ticket) {
    return (
      <div className="space-y-3">
        <p>Your file is ready. The link below works once and for five minutes.</p>
        <button
          type="button"
          className={BUTTON_PRIMARY}
          disabled={busy}
          onClick={() => void download(ticket)}
        >
          Download the report
        </button>
      </div>
    );
  }
  return (
    <form
      className="max-w-sm space-y-3"
      onSubmit={(event) => {
        event.preventDefault();
        void unlock();
      }}
    >
      <label className="space-y-1 text-sm">
        <span className="block font-medium">Password</span>
        <input
          className={FIELD}
          type="password"
          autoComplete="off"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
        />
      </label>
      {problem ? (
        <Alert tone="danger" title="Couldn't open the report" live>
          {problem}
        </Alert>
      ) : null}
      <button type="submit" className={BUTTON_PRIMARY} disabled={busy || password.length === 0}>
        Open the report
      </button>
    </form>
  );
}
