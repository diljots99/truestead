"use client";

import { useState, useSyncExternalStore } from "react";

import { Button } from "@/components/ui/Button";
import { UX_FLAG_COOKIE, UX_FLAG_OFF } from "@/lib/nav";

function currentlyOn(): boolean {
  return !document.cookie.split("; ").includes(`${UX_FLAG_COOKIE}=${UX_FLAG_OFF}`);
}

/** The cookie only changes through this switch, which reloads the page, so there is nothing to watch. */
const subscribe = () => () => {};

/** Turns the new design on or off for this browser; takes effect on the next page load, and changes no data. */
export function NewDesignSwitch({ compact = false }: { compact?: boolean }) {
  // The server cannot read the cookie here, so hydration starts "on" (the default) and updates straight after.
  const on = useSyncExternalStore(subscribe, currentlyOn, () => true);
  const [busy, setBusy] = useState(false);

  async function change(next: boolean) {
    setBusy(true);
    const response = await fetch("/api/ux-flag", {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ on: next }),
    });
    if (response.ok) window.location.reload();
    else setBusy(false);
  }

  return (
    <div className="space-y-2">
      {compact ? null : <h2 className="font-serif text-lg font-semibold">New design</h2>}
      <p className="text-sm text-fg-secondary">
        {on
          ? "You are using the new design. Switch back at any time; nothing you recorded changes."
          : "Try the new menu: 12 places, a bottom bar on phones, and find anything with Ctrl+K. Nothing you recorded changes."}
      </p>
      <Button disabled={busy} onClick={() => void change(!on)} variant="secondary">
        {on ? "Go back to the old design" : "Try the new design"}
      </Button>
    </div>
  );
}
