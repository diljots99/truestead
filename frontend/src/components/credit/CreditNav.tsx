import Link from "next/link";

const LINKS = [
  { href: "/credit", label: "Overview" },
  { href: "/credit/reports", label: "Reports" },
  { href: "/credit/history", label: "Score history" },
  { href: "/credit/enquiries", label: "Enquiries" },
  { href: "/credit/disputes", label: "Disputes" },
  { href: "/credit/suggestions", label: "Suggestions" },
  { href: "/settings/credit", label: "Settings" },
];

/** The credit pages. */
export function CreditNav() {
  return (
    <nav aria-label="Credit" className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
      {LINKS.map((l) => (
        <Link key={l.href} className="text-fg-link underline hover:text-fg-link-hover" href={l.href}>
          {l.label}
        </Link>
      ))}
    </nav>
  );
}
