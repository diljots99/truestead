import type { Metadata } from "next";

import { SuggestionRow } from "@/components/assets/SuggestionRow";
import { Alert } from "@/components/ui/Alert";
import type { SuggestionView } from "@/lib/assets";
import { assetsGet } from "@/lib/assetsApi";
import { newDesignOn } from "@/lib/nav/uxFlagServer";
import { SuggestionsScreen } from "@/components/wealth/AssetsScreens";

export const metadata: Metadata = { title: "Asset suggestions" };

export default async function SuggestionsPage() {
  const out = await assetsGet<{ items: SuggestionView[] }>("/asset-suggestions");
  if (!out) {
    return (
      <Alert tone="danger" title="Couldn't load the suggestions">
        Try again in a moment.
      </Alert>
    );
  }
  if (await newDesignOn()) return <SuggestionsScreen items={out.items} />;
  return (
    <div className="space-y-4">
      <h1 className="text-2xl font-semibold">Asset suggestions</h1>
      {out.items.length === 0 ? (
        <p className="max-w-reading text-fg-secondary">No purchases look like assets right now.</p>
      ) : (
        <ul className="space-y-3">
          {out.items.map((s) => (
            <SuggestionRow key={s.id} suggestion={s} />
          ))}
        </ul>
      )}
    </div>
  );
}
