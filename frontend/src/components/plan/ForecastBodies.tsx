import Link from "next/link";

import { Money } from "@/components/Money";
import { FlagCard } from "@/components/forecast/FlagCard";
import { MinimumEditor, PlannedItemForm, ScenarioCreate } from "@/components/forecast/ForecastForms";
import { ProjectionChart } from "@/components/forecast/ProjectionChart";
import { ProjectionLabel } from "@/components/forecast/ProjectionLabel";
import { RangeText } from "@/components/forecast/RangeText";
import { RefreshButton } from "@/components/forecast/RefreshButton";
import { StaleRunAlert } from "@/components/forecast/StaleRunAlert";
import { PositionCard } from "@/components/forecast/PositionCard";
import { YearEndSavingsCard } from "@/components/forecast/YearEndSavingsCard";
import { EstimateChip } from "@/components/plan/PlanParts";
import { Alert } from "@/components/ui/Alert";
import { NotAvailableYet, ProtoCard, ProtoTable, SectionCard, StatGrid, StatusChip } from "@/components/ui/Page";
import {
  type Accuracy,
  type AccuracyRecord,
  type Assumption,
  type BalancePoint,
  type Comparison,
  type Flag,
  type Item,
  type Overview,
  type Position,
  type YearEnd,
  horizonWords,
  percentWords,
} from "@/lib/forecast";
import { dateWords, monthWords } from "@/lib/networth";

/** The six-month forecast (new design): the chart card, the same figures as a table, then what needs a look. */
export function ForecastOverviewBody({
  overview,
  points,
  position,
  year,
}: {
  overview: Overview;
  points: BalancePoint[];
  position: Position | null;
  year: YearEnd | null;
}) {
  return (
    <div className="space-y-4">
      <ProjectionLabel assumptionsUrl="/forecast/assumptions" />
      <StaleRunAlert provenance={overview} />
      {overview.warnings.map((w) => (
        <Alert key={`${w.code}-${w.account_id}`} tone="warning" title={w.text} />
      ))}
      <SectionCard title="Cash you can use, over the next year">
        <p>
          <EstimateChip />
        </p>
        <ProjectionChart points={points} flagDates={overview.flags.map((f) => f.first_breach_date)} title="Cash you can use" />
        <p className="text-sm text-fg-secondary">
          Worked out from your income and spending so far.{" "}
          <Link className="text-fg-link underline" href="/forecast/assumptions">
            See what it assumes
          </Link>
          .
        </p>
      </SectionCard>
      <ProtoTable
        caption="The same figures as a table"
        columns={[{ h: "When" }, { h: "Date" }, { h: "Estimated cash", num: true }]}
        rows={overview.horizons.map((h) => [horizonWords(h.key), dateWords(h.date), <RangeText key="r" range={h} />])}
        empty="The household total is not shown because it includes accounts you cannot see."
      />
      <SectionCard title="Shortfalls to look at">
        {overview.flags.length === 0 ? (
          <StatusChip tone="success">No shortfalls are projected</StatusChip>
        ) : (
          overview.flags.map((f) => <FlagCard key={`${f.account_id}-${f.first_breach_date}`} flag={f} />)
        )}
      </SectionCard>
      {position ? <PositionCard position={position} /> : null}
      {year ? <YearEndSavingsCard year={year} /> : null}
      <RefreshButton />
    </div>
  );
}

/** What the forecast expects to happen, plus the form to add something you know is coming. */
export function ItemsBody({ items, accounts }: { items: Item[]; accounts: { id: string; name: string }[] }) {
  return (
    <div className="space-y-4">
      <ProjectionLabel />
      <ProtoTable
        caption="What the forecast expects to happen"
        columns={[{ h: "Date" }, { h: "What" }, { h: "Amount", num: true }, { h: "Source" }]}
        rows={items.map((i) => [
          dateWords(i.date),
          `${i.direction === "in" ? "In: " : "Out: "}${i.name}`,
          <RangeText key="a" range={i.amount} estimate={i.exactness === "estimated"} />,
          i.source_kind.replaceAll("_", " "),
        ])}
        empty="Nothing is expected yet."
      />
      <ProtoCard title="Add something you know is coming">
        <PlannedItemForm accounts={accounts} />
      </ProtoCard>
    </div>
  );
}

const KIND_WORDS: Record<string, string> = {
  balance: "Starting balance",
  income: "Money coming in",
  obligation: "Bills and payments",
  spending: "Everyday spending",
  method: "How it is worked out",
};

/** What the forecast assumes, one row each. Switching one off is not stored yet. */
export function AssumptionsBody({ assumptions, children }: { assumptions: Assumption[]; children?: React.ReactNode }) {
  return (
    <div className="space-y-4">
      <ProjectionLabel />
      <ProtoTable
        caption="What the forecast assumes"
        columns={[{ h: "Assumption" }, { h: "Basis" }]}
        rows={assumptions.map((a) => [a.text, a.as_of ? `${KIND_WORDS[a.kind] ?? a.kind}, as of ${dateWords(a.as_of)}` : (KIND_WORDS[a.kind] ?? a.kind)])}
        empty="There are no assumptions to list yet."
      />
      <NotAvailableYet>Switching an assumption off is not stored yet. To change what the forecast rests on, change the record behind it.</NotAvailableYet>
      {children}
    </div>
  );
}

/** Months where money may run short, then the lowest balance to keep per account. */
export function FlagsBody({
  flags,
  accounts,
  names,
  children,
}: {
  flags: Flag[];
  accounts: { id: string; name: string }[];
  names: Map<string, string>;
  children?: React.ReactNode;
}) {
  return (
    <div className="space-y-4">
      <ProjectionLabel />
      <ProtoTable
        caption="Months where money may run short"
        columns={[{ h: "Date" }, { h: "Account" }, { h: "Expected balance", num: true }, { h: "Why" }]}
        rows={flags.map((f) => [
          dateWords(f.first_breach_date),
          names.get(f.account_id) ?? "An account",
          <Money key="b" value={f.lowest_balance} />,
          `${f.cause.name}${f.suggestion ? `. ${f.suggestion.text}` : ""}`,
        ])}
        empty="No shortfalls are projected."
      />
      <ProtoCard title="Save the minimum">
        {accounts.length === 0 ? (
          <p className="text-sm text-fg-secondary">No accounts yet.</p>
        ) : (
          accounts.map((a) => <MinimumEditor key={a.id} accountId={a.id} accountName={a.name} />)
        )}
      </ProtoCard>
      {children}
    </div>
  );
}

/** What-if scenarios in a table, with the form to start one. */
export function ScenariosBody({ scenarios }: { scenarios: { id: string; name: string; note: string | null }[] }) {
  return (
    <div className="space-y-4">
      <p className="text-sm text-fg-secondary">A scenario is a what-if kept apart from your forecast. It never changes the forecast itself.</p>
      <ProtoTable
        caption="What-if scenarios"
        columns={[{ h: "Scenario" }, { h: "Change" }, { h: "Compare" }]}
        rows={scenarios.map((s) => [
          s.name,
          s.note ?? "Open it to see what it changes",
          <Link key="c" href={`/forecast/scenarios/${s.id}`} className="text-fg-link underline">
            Compare<span className="sr-only"> {s.name}</span>
          </Link>,
        ])}
        empty="No scenarios yet."
      />
      <ProtoCard title="Start a scenario">
        <ScenarioCreate />
      </ProtoCard>
    </div>
  );
}

/** One scenario beside the forecast: the horizons as a table, then any new shortfalls. */
export function ScenarioCompareBody({ comparison, children }: { comparison: Comparison; children?: React.ReactNode }) {
  return (
    <div className="space-y-4">
      <p>
        <Link href="/forecast/scenarios" className="text-sm text-fg-link underline">
          ← What-if
        </Link>
      </p>
      <p className="text-sm text-fg-secondary">Scenario, not a plan of record. Your base forecast has not changed.</p>
      {comparison.not_applying.length > 0 ? (
        <Alert tone="warning" title="Some changes no longer apply">
          {comparison.not_applying.length} change(s) point at something that is no longer in your forecast.
        </Alert>
      ) : null}
      <ProtoTable
        caption="Base forecast and scenario by horizon"
        columns={[{ h: "When" }, { h: "Current forecast", num: true }, { h: "With this change", num: true }, { h: "Difference", num: true }]}
        rows={comparison.horizons.map((h) => [
          horizonWords(h.key),
          <RangeText key="b" range={h.base} />,
          <RangeText key="s" range={h.scenario} />,
          <Money key="d" value={h.difference} flow="none" />,
        ])}
      />
      <SectionCard title="New shortfalls">
        {comparison.new_flags.length === 0 ? (
          <StatusChip tone="success">None</StatusChip>
        ) : (
          comparison.new_flags.map((f) => <FlagCard key={`${f.account_id}-${f.first_breach_date}`} flag={f} />)
        )}
        {comparison.cleared_flags.length > 0 ? (
          <p className="text-sm">It would clear {comparison.cleared_flags.length} shortfall(s) you have now.</p>
        ) : null}
      </SectionCard>
      {children}
    </div>
  );
}

/** How accurate past forecasts turned out: three figures, then each comparison. */
export function AccuracyBody({ summary, records }: { summary: Accuracy; records: AccuracyRecord[] }) {
  return (
    <div className="space-y-4">
      {summary.enough_history && summary.typical_error && summary.within_range_share ? (
        <StatGrid
          items={[
            { title: "Typical miss", value: <Money value={summary.typical_error} /> },
            { title: "Landed inside the range", value: percentWords(summary.within_range_share) },
            { title: "Comparisons so far", value: summary.comparisons },
          ]}
        />
      ) : (
        <p className="rounded-card border border-dashed border-line-default p-4 text-sm">
          {summary.message ?? "Not enough history yet"}. Figures appear after eight comparisons; {summary.comparisons} so far.
        </p>
      )}
      <ProtoTable
        caption="Past forecasts and what happened"
        columns={[{ h: "Made on" }, { h: "For" }, { h: "Expected", num: true }, { h: "Actual", num: true }, { h: "Result" }]}
        rows={records.map((r) => [
          dateWords(r.made_on),
          monthWords(r.due_on.slice(0, 7)),
          <Money key="e" value={r.projected.expected} />,
          r.actual ? <Money key="a" value={r.actual} /> : "Not yet",
          r.status === "measured" ? (r.within_range ? "Within range" : "Outside the range") : r.status === "pending" ? "Waiting" : `Could not be measured: ${r.reason ?? "no data"}`,
        ])}
        empty="No past forecasts have been compared yet."
      />
    </div>
  );
}
