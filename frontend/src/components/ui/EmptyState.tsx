import type { ReactNode } from "react";

/** What to say when there is nothing to show yet: what this is, and the one action to start. */
export function EmptyState({ title, body, action }: { title: string; body?: string; action?: ReactNode }) {
  return (
    <div className="grid justify-items-center gap-2 rounded-card border border-dashed border-line-default p-8 text-center">
      <h3 className="font-serif text-lg font-semibold text-fg-primary">{title}</h3>
      {body ? <p className="max-w-prose text-sm text-fg-secondary">{body}</p> : null}
      {action ? <div className="mt-2">{action}</div> : null}
    </div>
  );
}
