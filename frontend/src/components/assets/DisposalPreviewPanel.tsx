import { Money } from "@/components/Money";
import type { DisposalPreview } from "@/lib/assets";

/** The two figures kept apart: the result against cost, and the gain or loss against carried value. */
export function DisposalPreviewPanel({ preview }: { preview: DisposalPreview }) {
  return (
    <dl className="space-y-2 rounded-card border border-border bg-surface p-4">
      <div>
        <dt className="text-sm text-fg-secondary">{preview.labels.ledger_result ?? "Result against cost"}</dt>
        <dd>
          <Money value={preview.ledger_result} />
        </dd>
      </div>
      <div>
        <dt className="text-sm text-fg-secondary">
          {preview.labels.gain_loss ?? "Gain or loss against carried value"}
        </dt>
        <dd>
          {preview.gain_loss_known ? (
            <Money value={preview.gain_loss} />
          ) : (
            <>
              <Money value={null} />
              <span className="ml-2 text-sm text-fg-secondary">
                No value was recorded, so the gain or loss can&apos;t be worked out.
              </span>
            </>
          )}
        </dd>
      </div>
    </dl>
  );
}
