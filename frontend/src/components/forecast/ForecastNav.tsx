import Link from "next/link";

const LINKS = [
  { href: "/forecast", label: "Overview" },
  { href: "/forecast/items", label: "Expected items" },
  { href: "/forecast/flags", label: "Shortfalls" },
  { href: "/forecast/disposable-income", label: "Disposable income" },
  { href: "/forecast/scenarios", label: "Scenarios" },
  { href: "/forecast/accuracy", label: "Accuracy" },
  { href: "/forecast/assumptions", label: "Assumptions" },
  { href: "/forecast/settings", label: "Settings" },
];

/** The forecast's sub-pages. */
export function ForecastNav() {
  return (
    <nav aria-label="Forecast" className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
      {LINKS.map((l) => (
        <Link key={l.href} className="text-fg-link underline hover:text-fg-link-hover" href={l.href}>
          {l.label}
        </Link>
      ))}
    </nav>
  );
}
