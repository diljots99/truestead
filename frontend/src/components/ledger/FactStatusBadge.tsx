import { BadgeCheck, Calculator, CircleHelp, PencilLine } from "lucide-react";

const STATUS = {
  Verified: {
    icon: BadgeCheck,
    cls: "bg-fact-verified-bg text-fact-verified-fg border-fact-verified-border",
  },
  Derived: { icon: Calculator, cls: "bg-fact-derived-bg text-fact-derived-fg border-fact-derived-border" },
  Inferred: {
    icon: PencilLine,
    cls: "bg-fact-inferred-bg text-fact-inferred-fg border-fact-inferred-border",
  },
  Unknown: {
    icon: CircleHelp,
    cls: "bg-fact-unknown-bg text-fact-unknown-fg border-fact-unknown-border border-dashed",
  },
} as const;

const HELP: Record<keyof typeof STATUS, string> = {
  Verified: "Matched to evidence such as a statement line or receipt.",
  Derived: "Calculated from other recorded facts.",
  Inferred: "Entered by you; not yet matched to a statement. Counted in full.",
  Unknown: "Not known yet. Never counted as zero.",
};

/** Fact status as icon + word (constitution Principle II); never a coloured dot alone. */
export function FactStatusBadge({ status }: { status: string | null | undefined }) {
  const key = (status && status in STATUS ? status : "Unknown") as keyof typeof STATUS;
  const { icon: Icon, cls } = STATUS[key];
  return (
    <span
      title={HELP[key]}
      className={`inline-flex min-h-6 items-center gap-1 rounded-badge border px-2 text-xs ${cls}`}
    >
      <Icon aria-hidden="true" className="size-3.5" />
      {status ? key : "Draft"}
    </span>
  );
}
