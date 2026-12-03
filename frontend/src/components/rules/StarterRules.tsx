"use client";

import { useState } from "react";

import { f05 } from "@/lib/f05";

export interface StarterRule {
  key: string;
  name: string;
  enabled: boolean;
}

/** The starter rules that ship with the app, each with a switch. Your own rules always win. */
export function StarterRules({ initial }: { initial: StarterRule[] }) {
  const [rules, setRules] = useState(initial);
  const [error, setError] = useState<string | null>(null);

  async function flip(rule: StarterRule) {
    const result = await f05("PATCH", `/categorisation/starter-rules/${rule.key}`, { enabled: !rule.enabled });
    if (result.ok) {
      setRules((rs) => rs.map((r) => (r.key === rule.key ? { ...r, enabled: !r.enabled } : r)));
      setError(null);
    } else setError(result.message);
  }

  if (rules.length === 0) return <p className="text-fg-secondary">There are no starter rules.</p>;
  return (
    <div className="space-y-2">
      {error ? (
        <p role="alert" className="text-sm text-danger-fg">
          {error}
        </p>
      ) : null}
      <ul className="divide-y divide-line-subtle rounded-card border border-line-subtle bg-surface">
        {rules.map((r) => (
          <li key={r.key} className="flex min-h-12 items-center gap-3 px-4 py-2">
            <label className="flex flex-1 items-center gap-3">
              <input type="checkbox" role="switch" checked={r.enabled} onChange={() => void flip(r)} className="size-4" />
              <span>{r.name}</span>
            </label>
            <span className="text-sm text-fg-secondary">{r.enabled ? "On" : "Off"}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}
