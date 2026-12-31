import { SubTabs } from "@/components/ui/Page";

const NET_WORTH = [
  { id: "history", label: "Over time", href: "/net-worth/history" },
  { id: "liquidity", label: "What is available", href: "/net-worth/liquidity" },
  { id: "savings", label: "What you saved", href: "/cash-flow" },
];

const HEALTH = [
  { id: "score", label: "Score", href: "/health-score" },
  { id: "history", label: "History", href: "/health-score/history" },
  { id: "settings", label: "Settings", href: "/health-score/settings" },
];

/** The prototype's second row under Home > Net worth. */
export function NetWorthTabs({ current }: { current: "history" | "liquidity" | "savings" }) {
  return <SubTabs label="Net worth pages" current={current} tabs={NET_WORTH} />;
}

/** The prototype's second row under Home > Health score. */
export function HealthTabs({ current }: { current: "score" | "history" | "settings" }) {
  return <SubTabs label="Health score pages" current={current} tabs={HEALTH} />;
}
