import Link from "next/link";

const LINKS = [
  { href: "/insurance", label: "Policies" },
  { href: "/insurance/renewals", label: "Renewals" },
  { href: "/insurance/coverage", label: "Cover" },
  { href: "/insurance/claims", label: "Claims" },
  { href: "/insurance/access", label: "Sharing" },
];

/** The insurance manager's sub-pages. */
export function InsuranceNav() {
  return (
    <nav aria-label="Insurance" className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
      {LINKS.map((l) => (
        <Link key={l.href} className="text-fg-link underline hover:text-fg-link-hover" href={l.href}>
          {l.label}
        </Link>
      ))}
    </nav>
  );
}
