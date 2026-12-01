/** Placeholder that keeps the layout stable while data loads (design-system/components.md). */
export function Skeleton({ label, rows = 4 }: { label: string; rows?: number }) {
  return (
    <div aria-busy="true" className="space-y-3">
      <span className="sr-only">{label}</span>
      {Array.from({ length: rows }, (_, i) => (
        <div
          key={i}
          aria-hidden="true"
          className="h-10 rounded-control bg-surface-sunken motion-safe:animate-pulse"
        />
      ))}
    </div>
  );
}
