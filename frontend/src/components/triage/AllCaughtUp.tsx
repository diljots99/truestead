import Link from "next/link";

import { StatusChip } from "@/components/ui/Page";

/** The prototype's "done" card: nothing is waiting in this queue. */
export function AllCaughtUp({ children }: { children: string }) {
  return (
    <div className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
      <p>
        <StatusChip tone="success">All caught up</StatusChip>
      </p>
      <p>{children}</p>
      <Link
        href="/"
        className="inline-flex min-h-10 items-center rounded-control border border-line-input px-4 text-sm font-medium hover:bg-surface-sunken"
      >
        Back to home
      </Link>
    </div>
  );
}
