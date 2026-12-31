import Decimal from "decimal.js";

import { Money } from "@/components/Money";
import { AisMatchList } from "@/components/tax/AisMatchList";
import { DeductionRoomBar } from "@/components/tax/DeductionRoomBar";
import { EstimateLabel } from "@/components/tax/EstimateLabel";
import { PackRequest } from "@/components/tax/PackRequest";
import { RegimeComparison } from "@/components/tax/RegimeComparison";
import { RuleSetReview } from "@/components/tax/RuleSetReview";
import { WhatIfPanel } from "@/components/tax/WhatIfPanel";
import { EstimateChip } from "@/components/plan/PlanParts";
import { Alert } from "@/components/ui/Alert";
import { LinkButton, ProtoCard, ProtoTable, SectionCard, StatGrid, StatusChip } from "@/components/ui/Page";
import { dateWords } from "@/lib/networth";
import {
  type AisItem,
  type DeductionSection,
  type Draft,
  type Estimate,
  type RuleSetVersion,
  approvalWords,
  regimeWords,
  statusWords,
  yearLabel,
} from "@/lib/tax";

/** The tax estimate (new design): the two regimes as headline figures, the comparison, and what this estimate is. */
export function TaxOverviewBody({ estimate }: { estimate: Estimate }) {
  const lower = estimate.comparison.lower_regime;
  return (
    <div className="space-y-4">
      <EstimateLabel
        label={estimate.label}
        ruleSet={estimate.rule_set}
        basisDate={estimate.basis_date}
        reasons={estimate.provisional_reasons}
      />
      {estimate.needs_confirmation.map((n) => (
        <Alert key={n.message} tone="warning" title="Please confirm">
          {n.message}
        </Alert>
      ))}
      <StatGrid
        items={[
          { title: "Old regime tax", value: <Money value={estimate.old.total_tax} />, note: lower === "old" ? "The lower of the two" : undefined },
          { title: "New regime tax", value: <Money value={estimate.new.total_tax} />, note: lower === "new" ? "The lower of the two" : undefined },
          { title: "Lower by", value: <Money value={estimate.comparison.difference} />, note: `Under the ${regimeWords(lower)}` },
          {
            title: estimate.expected_refund ? "Refund expected" : "Still to pay",
            value: estimate.paid_so_far ? <Money value={estimate.remaining_or_refund} /> : "Unknown",
            note: estimate.paid_so_far ? <>Paid so far <Money value={estimate.paid_so_far} /></> : "No tax paid is recorded yet",
          },
        ]}
      />
      <SectionCard title="Compare the two regimes">
        <p>
          <EstimateChip />
        </p>
        <RegimeComparison estimate={estimate} />
      </SectionCard>
      <ProtoCard title="About this estimate">
        <p>
          It uses the tax rules you approved for assessment year {estimate.rule_set.assessment_year}, and what Truestead already knows. It does not file anything.
        </p>
      </ProtoCard>
      {estimate.flags_for_ca.length > 0 ? (
        <SectionCard title="Worth raising with your chartered accountant">
          {estimate.flags_for_ca.map((f) => (
            <Alert key={f.message} tone="info" title={f.message} />
          ))}
        </SectionCard>
      ) : null}
    </div>
  );
}

/** Deductions found in your records, one row per item, then how much room each section has left. */
export function DeductionsBody({ sections }: { sections: DeductionSection[] }) {
  const rows = sections.flatMap((s) =>
    s.items.map((i) => [
      s.name,
      i.label,
      <Money key={`${s.section}-${i.label}`} value={i.amount} />,
      <StatusChip key="s" tone={i.state === "needs_confirmation" ? "warning" : "success"}>
        {statusWords(i.state)}
      </StatusChip>,
    ]),
  );
  return (
    <div className="space-y-4">
      <ProtoTable
        caption="Deductions found in your records"
        columns={[{ h: "Section" }, { h: "From" }, { h: "Amount", num: true }, { h: "State" }]}
        rows={rows}
        empty="No deductions were found in your records."
      />
      <SectionCard title="Room left in each section">
        {sections.map((s) => (
          <DeductionRoomBar key={s.section} section={s} />
        ))}
      </SectionCard>
    </div>
  );
}

const MATCH_WORDS = { matched: "Yes", differs: "Check", missing_in_platform: "Not in your records" } as const;

/** AIS and 26AS lines against your records, then the lines still to explain. */
export function AisBody({ items }: { items: AisItem[] }) {
  const open = items.filter((i) => i.match_status !== "matched");
  return (
    <div className="space-y-4">
      <ProtoTable
        caption="Annual information statement and 26AS, compared with your records"
        columns={[{ h: "Item" }, { h: "AIS says", num: true }, { h: "Your records", num: true }, { h: "Match" }]}
        rows={items.map((i) => [
          i.source_name,
          <Money key="r" value={i.reported_amount} />,
          <Money key="p" value={i.platform_amount} />,
          MATCH_WORDS[i.match_status],
        ])}
        empty="Nothing was read from this document."
      />
      {open.length > 0 ? (
        <SectionCard title="Lines to explain">
          <AisMatchList items={open} />
        </SectionCard>
      ) : null}
      <LinkButton href="/documents">Add the AIS file</LinkButton>
    </div>
  );
}

/** No AIS yet: say so and point to where the file goes. */
export function AisEmptyBody() {
  return (
    <div className="space-y-4">
      <Alert tone="info" title="No AIS or 26AS has been read for this year">
        Add the statement to your documents first; it is read here once it is there.
      </Alert>
      <LinkButton href="/documents" primary>
        Add the AIS file
      </LinkButton>
    </div>
  );
}

/** Try a deduction, extra income or an exemption. */
export function WhatIfBody({ person, year, sections }: { person: string; year: number; sections: { id: string; name: string }[] }) {
  return (
    <ProtoCard title="Work it out">
      <WhatIfPanel person={person} year={year} sections={sections} />
    </ProtoCard>
  );
}

/** The CA pack: what goes in it, then the request. */
export function PackBody({ person, year, estimate }: { person: string; year: number; estimate: Estimate | null }) {
  const gross = estimate ? new Decimal(estimate.new.gross_total_income.amount) : null;
  const rows: (string | React.ReactNode)[][] = estimate
    ? [
        ["Income", <Money key="i" value={estimate.new.gross_total_income} />, estimate.provisional_reasons.length === 0 ? "Ready" : "Provisional"],
        ["Deductions", `${estimate.old.deductions.length} lines under the old regime`, estimate.needs_confirmation.length === 0 ? "Ready" : `${estimate.needs_confirmation.length} to confirm`],
        ["Questions to raise", "Flags for your chartered accountant", estimate.flags_for_ca.length === 0 ? "None" : `${estimate.flags_for_ca.length} items`],
      ]
    : [];
  void gross;
  return (
    <div className="space-y-4">
      <ProtoTable
        caption={`A pack for your chartered accountant, ${yearLabel(year)}`}
        columns={[{ h: "Part" }, { h: "Contents" }, { h: "State" }]}
        rows={rows}
        empty="The contents show once the tax rules for this year are approved."
      />
      <ProtoCard title="Prepare the pack">
        <p className="text-sm text-fg-secondary">Financial year {yearLabel(year)}</p>
        <PackRequest person={person} year={year} />
      </ProtoCard>
    </div>
  );
}

/** Rule sets and drafts as a table, then the review where you approve. */
export function RulesBody({ versions, drafts, owner }: { versions: RuleSetVersion[]; drafts: Draft[]; owner: boolean }) {
  const rows = [
    ...drafts.map((d) => ["Draft rules", `Assessment year ${d.assessment_year}`, d.status === "checked_passed" ? "Draft waiting for review" : d.status.replaceAll("_", " ")]),
    ...versions.map((v) => [`Rules, version ${v.version}`, `Assessment year ${v.assessment_year}`, `${approvalWords(v.approval_state)}, published ${dateWords(v.published_at.slice(0, 10))}`]),
  ];
  return (
    <div className="space-y-4">
      <ProtoTable
        caption="Tax rules are approved by you, not by this app"
        columns={[{ h: "Rule set" }, { h: "Year" }, { h: "State" }]}
        rows={rows}
        empty="No rules have been published yet."
      />
      <RuleSetReview versions={versions} drafts={drafts} owner={owner} />
    </div>
  );
}
