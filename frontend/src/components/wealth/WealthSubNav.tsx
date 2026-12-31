import Link from "next/link";

/** The pages under each Wealth and cover tab, in the prototype's order (its `subnav`). */
export const WEALTH_SUBNAV = {
  investments: {
    label: "Investments",
    links: [
      ["/investments", "Holdings"],
      ["/investments/allocation", "Allocation"],
      ["/investments/returns", "Returns"],
      ["/investments/sips", "SIPs"],
      ["/investments/retirement", "Retirement"],
      ["/investments/gold", "Gold and silver"],
      ["/investments/import", "Import"],
      ["/investments/discrepancies", "Differences"],
      ["/investments/cash-legs", "Unmatched payments"],
    ],
  },
  assets: {
    label: "Assets",
    links: [
      ["/assets", "Assets"],
      ["/warranties", "Warranties"],
      ["/assets/suggestions", "Suggestions"],
    ],
  },
  insurance: {
    label: "Insurance",
    links: [
      ["/insurance", "Policies"],
      ["/insurance/new", "Add a policy"],
      ["/insurance/coverage", "Who is covered"],
      ["/insurance/claims", "Claims"],
      ["/insurance/renewals", "Renewals"],
      ["/insurance/access", "Sharing"],
    ],
  },
  credit: {
    label: "Credit",
    links: [
      ["/credit", "Overview"],
      ["/credit/reports", "Reports"],
      ["/credit/history", "Score history"],
      ["/credit/enquiries", "Enquiries"],
      ["/credit/disputes", "Disputes"],
      ["/credit/suggestions", "Suggestions"],
    ],
  },
} as const;

export type WealthTab = keyof typeof WEALTH_SUBNAV;

/** Links to the other pages under the same tab. The page you are on is marked, and wraps rather than scrolls at 375 px. */
export function WealthSubNav({ tab, current }: { tab: WealthTab; current: string }) {
  const { label, links } = WEALTH_SUBNAV[tab];
  return (
    <nav aria-label={`${label} pages`} className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
      {links.map(([href, text]) => (
        <Link
          key={href}
          href={href}
          aria-current={href === current ? "page" : undefined}
          className="min-h-8 py-1 text-fg-link underline hover:text-fg-link-hover aria-[current=page]:font-semibold aria-[current=page]:text-fg-primary aria-[current=page]:no-underline"
        >
          {text}
        </Link>
      ))}
    </nav>
  );
}
