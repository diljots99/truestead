import Link from "next/link";

import { EmptyState } from "@/components/ui/EmptyState";

/** A place the design shows but whose feature is not built yet. It never looks like a working page (FR-013). */
export function ComingSoon({ title }: { title: string }) {
  return (
    <EmptyState
      title={`${title} is coming soon`}
      body="This part is planned and is not available yet. Nothing here is saved."
      action={<Link href="/" className="text-sm font-medium text-action-primary underline">Back to Home</Link>}
    />
  );
}
