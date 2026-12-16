import Link from "next/link";
import type { ReactNode } from "react";

import { StatusBadge } from "@/components/insurance/StatusBadge";
import { Money } from "@/components/Money";
import { LinkButton, NotAvailableYet, PageHeader, ProtoTable, SectionCard, StatGrid } from "@/components/ui/Page";
import { displayDate } from "@/lib/dates";
import { type ClaimRow, type CoverageData, type CoverLine, type PolicyCard, type PolicyDetail, type WaitingPeriod, inr, policyTypeLabel } from "@/lib/insurance";

import { WealthSubNav } from "./WealthSubNav";

const EVENT: Record<string, string> = {
  filed: "Filed",
  queried: "Documents asked",
  approved: "Approved",
  settled: "Settled",
  rejected: "Rejected",
  closed: "Closed",
};

const policyName = (p: { insurer_name: string; plan_name: string | null }) => `${p.insurer_name}${p.plan_name ? `, ${p.plan_name}` : ""}`;

/** Insurance > Policies: policies with cover, premium and renewal. */
export function PoliciesScreen({ items }: { items: PolicyCard[] }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Insurance" actions={<LinkButton href="/insurance/new" primary>Add a policy</LinkButton>} />
      <WealthSubNav tab="insurance" current="/insurance" />
      <ProtoTable
        caption="Policies"
        columns={[{ h: "Policy" }, { h: "Cover", num: true }, { h: "Premium a year", num: true }, { h: "Renews" }, { h: "State" }]}
        rows={items.map((p) => [
          <span key="n">
            <Link className="text-fg-link underline" href={`/insurance/${p.id}`}>
              {policyName(p)}
            </Link>
            <span className="block text-fg-secondary">
              {policyTypeLabel(p.policy_type)}
              {p.number_last4 ? `, number ending ${p.number_last4}` : ""}
            </span>
          </span>,
          <Money key="c" value={inr(p.sum_assured)} reason="sum insured not recorded" />,
          <Link key="p" className="text-fg-link underline" href={`/insurance/${p.id}`}>
            See premiums <span className="sr-only">for {policyName(p)}</span>
          </Link>,
          p.renewal_date ? displayDate(p.renewal_date) : "Not set",
          <StatusBadge key="s" status={p.status} label={p.status_label} />,
        ])}
        empty="No policies yet. Add your first policy."
      />
      <p className="text-sm text-fg-secondary">A premium counts as paid only when it matches a payment in your records.</p>
    </div>
  );
}

/** Insurance > One policy: cover and premium, waiting periods, then premiums. */
export function PolicyScreen({ policy, waiting, premiums }: { policy: PolicyDetail; waiting: WaitingPeriod[]; premiums: ReactNode }) {
  return (
    <div className="space-y-4">
      <p>
        <Link className="text-fg-link underline" href="/insurance">
          ← All policies
        </Link>
      </p>
      <PageHeader title={policyName(policy)} description={policyTypeLabel(policy.policy_type)} actions={<StatusBadge status={policy.status} label={policy.status_label} />} />
      <StatGrid
        items={[
          { title: "Cover", value: <Money value={inr(policy.sum_assured)} reason="sum insured not recorded" /> },
          { title: "Term ends", value: policy.term_end_date ? displayDate(policy.term_end_date) : "Not set", note: policy.renewal_date ? `Renews ${displayDate(policy.renewal_date)}` : undefined },
        ]}
      />
      {policy.nominee_note ? <p className="text-fg-secondary">{policy.nominee_note}</p> : null}
      <ProtoTable
        caption="Waiting periods"
        columns={[{ h: "Waiting period" }, { h: "Ends" }]}
        rows={waiting.map((w) => [w.label || w.kind.replace(/_/g, " "), displayDate(w.ends_on)])}
        empty="No waiting periods recorded."
      />
      <SectionCard title="Premiums">{premiums}</SectionCard>
    </div>
  );
}

/** Insurance > Add a policy. */
export function NewPolicyScreen({ form }: { form: ReactNode }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Add a policy" />
      <WealthSubNav tab="insurance" current="/insurance/new" />
      {form}
    </div>
  );
}

const sumOf = (lines: CoverLine[]): ReactNode => {
  if (lines.length === 0) return "None";
  if (lines.some((l) => l.sum_assured_status === "Unknown" || !l.sum_assured)) return <Money value={null} reason="not recorded" />;
  const total = lines.reduce((s, l) => s + Number(l.sum_assured), 0);
  return <Money value={inr(total.toFixed(2))} />;
};

/** Insurance > Who is covered: people and things against your targets. Facts from your policies, not advice. */
export function CoverScreen({ data }: { data: CoverageData }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Who is covered" />
      <WealthSubNav tab="insurance" current="/insurance/coverage" />
      <ProtoTable
        caption="Who and what is covered"
        columns={[{ h: "Person or thing" }, { h: "Life", num: true }, { h: "Health", num: true }, { h: "Personal accident", num: true }, { h: "Critical illness", num: true }]}
        rows={data.people.map((p) => [
          <span key="n">
            {p.name}
            {p.no_health_cover && p.no_health_cover_text ? <span className="block text-warning-fg">{p.no_health_cover_text}</span> : null}
          </span>,
          sumOf(p.life),
          sumOf(p.health),
          sumOf(p.personal_accident),
          sumOf(p.critical_illness),
        ])}
        empty="No one is covered yet. Add a policy."
      />
      {data.assets.length > 0 ? (
        <ProtoTable
          caption="Things you own"
          columns={[{ h: "Thing" }, { h: "Insured" }]}
          rows={data.assets.map((a) => [
            a.label,
            a.insured ? `Until ${a.until ? displayDate(a.until) : "not set"}` : `Not insured${a.uninsured_since ? ` since ${displayDate(a.uninsured_since)}` : ""}`,
          ])}
        />
      ) : null}
      <ProtoTable
        caption="Your targets"
        columns={[{ h: "Target" }, { h: "Target amount", num: true }, { h: "Cover", num: true }, { h: "Difference", num: true }]}
        rows={data.targets.map((t) => [
          <span key="l">
            {t.label}
            {t.target_status === "Unknown" ? <span className="block text-fg-secondary">Unknown until we have: {t.missing_inputs.join(", ")}.</span> : null}
          </span>,
          <Money key="a" value={inr(t.target_amount)} />,
          <Money key="c" value={inr(t.cover)} />,
          <Money key="d" value={inr(t.difference)} />,
        ])}
        empty="No targets set."
      />
      <NotAvailableYet>Setting cover targets from this screen is not available yet. This is not advice on how much cover you need.</NotAvailableYet>
      {data.excluded_note ? <p className="text-sm text-fg-secondary">{data.excluded_note}</p> : null}
    </div>
  );
}

/** Insurance > Claims: claims and their progress. */
export function ClaimsScreen({ claims, policies }: { claims: ClaimRow[]; policies: Map<string, PolicyCard> }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Claims" />
      <WealthSubNav tab="insurance" current="/insurance/claims" />
      <ProtoTable
        caption="Claims and their progress"
        columns={[{ h: "Policy" }, { h: "For" }, { h: "Raised" }, { h: "Claimed", num: true }, { h: "State" }]}
        rows={claims.map((c) => {
          const p = policies.get(c.policy_id);
          return [
            p ? <Link key="p" className="text-fg-link underline" href={`/insurance/${p.id}`}>{policyName(p)}</Link> : "A policy",
            c.provider_name || (p?.insured.map((i) => i.name).filter(Boolean).join(", ") ?? "") || "Not recorded",
            displayDate(c.event_date),
            <span key="a">
              <Money value={inr(c.claimed_amount)} />
              {c.settled_amount ? (
                <span className="block text-fg-secondary">
                  paid <Money value={inr(c.settled_amount)} />, left to you <Money value={inr(c.out_of_pocket)} />
                </span>
              ) : null}
            </span>,
            <StatusBadge key="s" status={c.status} label={EVENT[c.status] ?? c.status} />,
          ];
        })}
        empty="No claims recorded."
      />
      <NotAvailableYet>Starting a claim and marking one settled are not available here yet.</NotAvailableYet>
    </div>
  );
}

/** Insurance > Renewals: policies due to renew. */
export function RenewalsScreen({ rows }: { rows: { policy_id: string; insurer_name: string; renewal_date: string; days_left: number }[] }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Renewals" />
      <WealthSubNav tab="insurance" current="/insurance/renewals" />
      <ProtoTable
        caption="Policies due to renew in the next four months"
        columns={[{ h: "Policy" }, { h: "Renews" }, { h: "Days left", num: true }]}
        rows={rows.map((r) => [
          <Link key="p" className="text-fg-link underline" href={`/insurance/${r.policy_id}`}>
            {r.insurer_name}
          </Link>,
          displayDate(r.renewal_date),
          String(r.days_left),
        ])}
        empty="Nothing is due for renewal in the next four months."
      />
    </div>
  );
}

/** Insurance > Sharing. */
export function SharingScreen({ table }: { table: ReactNode }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Sharing" />
      <WealthSubNav tab="insurance" current="/insurance/access" />
      {table}
      <NotAvailableYet>Sharing a policy with a new person is not available from this screen yet. You can remove access here.</NotAvailableYet>
    </div>
  );
}
