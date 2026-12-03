"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { csrfToken } from "@/lib/api/client";
import { problemText } from "@/lib/categories";
import { ALERT_TYPE_WORDS, CHANNEL_WORDS, type NotificationSettings } from "@/lib/obligations";

/** Each way to be reached, with what it may say. Messages never carry amounts unless you opt in. */
export function ChannelSettings({ settings }: { settings: NotificationSettings }) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);

  async function change(channel: string, body: Record<string, unknown>) {
    setProblem(null);
    const response = await fetch(`/api/v1/me/channels/${channel}`, {
      method: "PATCH",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": csrfToken(),
        "Idempotency-Key": crypto.randomUUID(),
      },
      body: JSON.stringify(body),
    });
    if (!response.ok) {
      const error = (await response.json().catch(() => null)) as unknown;
      setProblem(problemText(error, "Couldn't save that. Check your connection and try again."));
      return;
    }
    router.refresh();
  }

  return (
    <div className="max-w-reading space-y-4">
      {problem ? (
        <Alert tone="danger" title="Not saved" live>
          {problem}
        </Alert>
      ) : null}
      <p className="text-sm text-fg-secondary">
        Quiet hours are {settings.quiet_start} to {settings.quiet_end}. Reminders wait until they end.
      </p>
      <ul className="space-y-4">
        {settings.channels.map((c) => {
          const soon = c.availability === "coming_soon";
          return (
            <li key={c.channel} className="rounded-card border border-line-input p-4">
              <h2 className="font-medium">{CHANNEL_WORDS[c.channel] ?? c.channel}</h2>
              {soon ? <p className="text-sm text-fg-secondary">Coming soon.</p> : null}
              {c.failing ? (
                <p className="text-sm text-warning-fg">Messages here are not getting through.</p>
              ) : null}
              {!soon ? (
                <div className="mt-2 space-y-2">
                  <label className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={c.enabled}
                      disabled={c.channel === "in_app"}
                      onChange={(e) => void change(c.channel, { enabled: e.target.checked })}
                    />
                    {c.channel === "in_app" ? "Always on" : "Send reminders here"}
                  </label>
                  {c.channel !== "in_app" ? (
                    <label className="flex items-center gap-2 text-sm">
                      <input
                        type="checkbox"
                        checked={c.include_amounts}
                        onChange={(e) => void change(c.channel, { include_amounts: e.target.checked })}
                      />
                      Include amounts and names
                    </label>
                  ) : null}
                  {c.address_hint ? (
                    <p className="text-sm text-fg-secondary">
                      {c.address_hint}
                      {c.verified ? "" : " (not confirmed yet)"}
                    </p>
                  ) : null}
                  {c.enabled && c.alert_types.length > 0 ? (
                    <p className="text-sm text-fg-secondary">
                      {c.alert_types.map((t) => ALERT_TYPE_WORDS[t] ?? t).join(", ")}
                    </p>
                  ) : null}
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
