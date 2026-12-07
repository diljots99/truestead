import Link from "next/link";

import { Alert } from "@/components/ui/Alert";

/** Shown when no figures can be made: no approved rules for the year, or the estimate could not load. */
export function NoRuleSet() {
  return (
    <Alert tone="warning" title="There is no estimate to show yet">
      <p>
        No figures are made until the household owner has approved the tax rules for this year. Ask your assistant
        to draft them, then review and approve them under{" "}
        <Link className="text-fg-link underline" href="/tax/rules">
          Tax rules
        </Link>
        .
      </p>
    </Alert>
  );
}
