import Link from "next/link";

export const PERIODS: { value: string; label: string }[] = [
  { value: "all", label: "Since the start" },
  { value: "fy", label: "This financial year" },
  { value: "1y", label: "1 year" },
  { value: "3y", label: "3 years" },
];

/** Choose the period returns are worked out over; the current one is marked, not just coloured. */
export function PeriodPicker({ current }: { current: string }) {
  return (
    <nav aria-label="Return period" className="flex flex-wrap gap-2">
      {PERIODS.map((p) => (
        <Link
          key={p.value}
          href={`/investments/returns?period=${p.value}`}
          aria-current={p.value === current ? "page" : undefined}
          className={`rounded-control border px-3 py-1 text-sm ${
            p.value === current ? "border-accent font-semibold" : "border-border"
          }`}
        >
          {p.label}
        </Link>
      ))}
    </nav>
  );
}
