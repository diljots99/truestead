import { trackedWords } from "@/lib/networth";

/** Record kinds nothing feeds yet: said plainly, so a missing kind is never read as zero. */
export function NotYetTracked({ kinds }: { kinds: string[] }) {
  if (kinds.length === 0) return null;
  return (
    <p className="text-sm text-fg-secondary">
      Not yet tracked: {kinds.map(trackedWords).join(", ")}. They are left out, not counted as ₹0.
    </p>
  );
}
