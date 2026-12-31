import { Money } from "@/components/Money";
import { AssumptionsPanel } from "@/components/optimizer/AssumptionsPanel";
import { CapacityBreakdown } from "@/components/optimizer/CapacityBreakdown";
import { Evaluator } from "@/components/optimizer/Evaluator";
import { LoanCostTable } from "@/components/optimizer/LoanCostTable";
import { PlanView } from "@/components/optimizer/PlanView";
import { RankingSettings, TaxInputForm } from "@/components/optimizer/SettingsForms";
import { BackLink, EstimateChip } from "@/components/plan/PlanParts";
import { ProtoCard, ProtoTable, StatGrid } from "@/components/ui/Page";
import { type Capacity, type LoanCostsResponse, type Objective, type Plan, ratePercent } from "@/lib/optimizer";

const ORDINALS = ["First", "Second", "Third", "Fourth", "Fifth", "Sixth", "Seventh", "Eighth", "Ninth", "Tenth"];

/** Loans ranked by what they really cost after tax, highest first. Unknown rates go last, unranked. */
export function rankLoans(costs: LoanCostsResponse["loan_costs"]): Map<string, string> {
  const known = costs
    .filter((c) => c.effective_rate !== null)
    .sort((a, b) => Number(b.effective_rate) - Number(a.effective_rate));
  return new Map(known.map((c, i) => [c.loan_id, ORDINALS[i] ?? `${i + 1}th`]));
}

/** Prepayment (new design): what is safe, what each loan costs, then the comparison form. */
export function OptimizerBody({ capacity, costs }: { capacity: Capacity; costs: LoanCostsResponse }) {
  const unknown = capacity.unknown_parts.length > 0;
  const order = rankLoans(costs.loan_costs);
  return (
    <div className="space-y-4">
      <StatGrid
        items={[
          {
            title: "Safe to prepay",
            value: unknown ? "Unknown" : <Money value={capacity.capacity} />,
            note: unknown ? "Some figures are missing" : <>Keeps <Money value={capacity.emergency_target} /> as an emergency reserve</>,
          },
        ]}
      />
      <ProtoTable
        caption="What each loan really costs"
        columns={[{ h: "Loan" }, { h: "Rate", num: true }, { h: "After tax", num: true }, { h: "Order" }]}
        rows={costs.loan_costs.map((c) => [c.label, ratePercent(c.nominal_rate), ratePercent(c.effective_rate), order.get(c.loan_id) ?? "Unknown"])}
        empty="No loans to compare yet. Add a loan and it will appear here."
      />
      <p className="text-sm text-fg-secondary">Order puts the loan that costs most after tax first.</p>
      <ProtoCard title="Compare ways to prepay">
        <p>
          <EstimateChip />
        </p>
        <Evaluator defaultAmount={unknown ? "" : capacity.capacity.amount} />
      </ProtoCard>
      <p className="text-sm text-fg-secondary">Make prepayments with your lender. Truestead does not move money.</p>
      <details className="rounded-card border border-line-subtle bg-surface p-4">
        <summary className="cursor-pointer font-medium">How this was worked out</summary>
        <div className="mt-4 space-y-6">
          <CapacityBreakdown capacity={capacity} />
          <LoanCostTable costs={costs.loan_costs} />
          <AssumptionsPanel assumptions={costs.assumptions} disclaimer={costs.disclaimer} />
        </div>
      </details>
    </div>
  );
}

/** The prepayment settings: your usual order, then tax details. */
export function PrepaySettingsBody({
  ranking,
  personId,
  assessmentYear,
}: {
  ranking: Objective[];
  personId: string;
  assessmentYear: string;
}) {
  return (
    <div className="space-y-4">
      <BackLink href="/optimizer">Prepayment</BackLink>
      <ProtoCard title="Save my order">
        <RankingSettings initial={ranking} />
      </ProtoCard>
      <ProtoCard title="Tax details">
        <p className="text-sm text-fg-secondary">
          Used to work out what a loan really costs after any tax benefit. Until the tax planner is here, enter them yourself.
        </p>
        <TaxInputForm personId={personId} assessmentYear={assessmentYear} />
      </ProtoCard>
    </div>
  );
}

/** One saved plan, under a link back to the comparison. */
export function PlanBody({ plan, nameOf }: { plan: Plan; nameOf: (loanId: string) => string }) {
  return (
    <div className="space-y-4">
      <BackLink href="/optimizer">Prepayment</BackLink>
      <PlanView plan={plan} nameOf={nameOf} />
    </div>
  );
}
