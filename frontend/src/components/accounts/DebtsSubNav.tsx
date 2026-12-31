import { SubTabs } from "@/components/ui/Page";

const PAGES = [
  { id: "loans", label: "Loans and prepay", href: "/loans" },
  { id: "cards", label: "Cards", href: "/cards" },
  { id: "costs", label: "Card costs", href: "/cards/costs" },
  { id: "calculators", label: "Calculators", href: "/loans/calculators" },
  { id: "new", label: "Add a loan", href: "/loans/new" },
];

/** The pages under the prototype's "Cards and loans" tab. A card's own bill, EMIs and settings open from the card. */
export function DebtsSubNav({ current }: { current: string }) {
  return <SubTabs label="Cards and loans pages" tabs={PAGES} current={current} />;
}
