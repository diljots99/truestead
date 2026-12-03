"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { call } from "@/lib/imports";

interface State {
  enabled: boolean;
  provider: string;
  model: string;
  base_url?: string | null;
  key_set: boolean;
}

/** Optional reading by your own AI provider, off by default (FR-009g, FR-035). */
export function AiReadingSettings({ state }: { state: State }) {
  const router = useRouter();
  const [form, setForm] = useState({ enabled: state.enabled, provider: state.provider, model: state.model, key: "", base: state.base_url ?? "" });
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setError(null);
    const body: Record<string, unknown> = { enabled: form.enabled, provider: form.provider, model: form.model };
    if (form.key) body.api_key = form.key;
    if (form.base) body.base_url = form.base;
    const result = await call("/ai-reading", "PUT", body);
    if (!result.ok) setError(result.data.detail ?? "That could not be saved.");
    else {
      setForm({ ...form, key: "" });
      router.refresh();
    }
  }

  async function remove() {
    await call("/ai-reading", "DELETE");
    router.refresh();
  }

  return (
    <div className="max-w-xl space-y-4">
      <Alert tone="warning" title="Statement text leaves Truestead when this is on">
        Only for a bank no reader knows. The text is sent to the provider you choose, with numbers and names hidden, using your
        own key. Whatever it reads is always checked by you before anything is posted.
      </Alert>
      <form className="space-y-3 rounded-card border border-line-subtle bg-surface p-4" onSubmit={(e) => { e.preventDefault(); void save(); }}>
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={form.enabled} onChange={(e) => setForm({ ...form, enabled: e.target.checked })} /> Use my AI provider for unknown formats
        </label>
        <label className="block text-sm">Provider
          <select className={FIELD} value={form.provider} onChange={(e) => setForm({ ...form, provider: e.target.value })}>
            <option value="anthropic">Anthropic</option>
            <option value="openai_compatible">Another provider (OpenAI-compatible)</option>
          </select>
        </label>
        {form.provider === "openai_compatible" && (
          <label className="block text-sm">Address<input className={FIELD} value={form.base} onChange={(e) => setForm({ ...form, base: e.target.value })} /></label>
        )}
        <label className="block text-sm">Model<input className={FIELD} value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} /></label>
        <label className="block text-sm">
          Your API key {state.key_set ? "(saved; leave empty to keep it)" : ""}
          <input className={FIELD} type="password" autoComplete="off" value={form.key} onChange={(e) => setForm({ ...form, key: e.target.value })} />
        </label>
        <div className="flex gap-2">
          <button type="submit" className={BUTTON_PRIMARY}>Save</button>
          {state.key_set && <button type="button" className={BUTTON_SECONDARY} onClick={() => void remove()}>Remove my key</button>}
        </div>
        {error && <p role="alert" className="text-sm text-danger-fg">{error}</p>}
      </form>
    </div>
  );
}
