import Link from "next/link";

const LINKS = [
  { href: "/tax", label: "Estimate" },
  { href: "/tax/deductions", label: "Deductions" },
  { href: "/tax/advance", label: "Advance tax" },
  { href: "/tax/ais", label: "AIS and 26AS" },
  { href: "/tax/what-if", label: "What if" },
  { href: "/tax/pack", label: "Pack for your CA" },
  { href: "/tax/rules", label: "Tax rules" },
];

/** The tax planner's sub-pages. */
export function TaxNav({ person }: { person?: string }) {
  const suffix = person ? `?person=${person}` : "";
  return (
    <nav aria-label="Tax planner" className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
      {LINKS.map((l) => (
        <Link
          key={l.href}
          className="text-fg-link underline hover:text-fg-link-hover"
          href={`${l.href}${suffix}`}
        >
          {l.label}
        </Link>
      ))}
    </nav>
  );
}
