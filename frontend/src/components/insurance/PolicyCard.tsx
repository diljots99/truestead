import Link from "next/link";

import { Money } from "@/components/Money";
import { StatusBadge } from "@/components/insurance/StatusBadge";
import { displayDate } from "@/lib/dates";
import { inr, policyTypeLabel, type PolicyCard as Card } from "@/lib/insurance";

/** One policy in the list: who insures it, how much, until when, and its status in words. */
export function PolicyCard({ policy }: { policy: Card }) {
  const names = policy.insured.map((i) => i.name).filter(Boolean);
  return (
    <li className="rounded-card border border-line-subtle bg-surface p-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <h2 className="text-lg font-semibold">
            <Link
              className="text-fg-link underline hover:text-fg-link-hover"
              href={`/insurance/${policy.id}`}
            >
              {policy.insurer_name}
              {policy.plan_name ? `, ${policy.plan_name}` : ""}
            </Link>
          </h2>
          <p className="text-sm text-fg-secondary">
            {policyTypeLabel(policy.policy_type)}
            {policy.number_last4 ? `, number ending ${policy.number_last4}` : ""}
          </p>
        </div>
        <StatusBadge status={policy.status} label={policy.status_label} />
      </div>
      <dl className="mt-3 grid gap-2 text-sm sm:grid-cols-3">
        <div>
          <dt className="text-fg-secondary">Sum insured</dt>
          <dd>
            <Money value={inr(policy.sum_assured)} />
          </dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Term ends</dt>
          <dd>{policy.term_end_date ? displayDate(policy.term_end_date) : "Unknown"}</dd>
        </div>
        <div>
          <dt className="text-fg-secondary">Covers</dt>
          <dd>{names.length > 0 ? names.join(", ") : "Not recorded"}</dd>
        </div>
      </dl>
    </li>
  );
}
