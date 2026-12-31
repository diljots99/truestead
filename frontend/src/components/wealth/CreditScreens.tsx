import Link from "next/link";
import type { ReactNode } from "react";

import { ScoreHistoryChart } from "@/components/credit/ScoreHistoryChart";
import { MatchBadge } from "@/components/credit/MatchBadge";
import { NotAvailableYet, PageHeader, ProtoTable, SectionCard, StatGrid, StatusChip } from "@/components/ui/Page";
import {
  type AccountRow,
  type HistorySeries,
  type ReportDetail,
  type ReportRow,
  type Score,
  type SuggestionRow,
  bureauLabel,
  flagLabel,
  scaleText,
  scoreText,
} from "@/lib/credit";
import { displayDate } from "@/lib/dates";

import { CreditSuggestionActions } from "./CreditSuggestionActions";
import { WealthSubNav } from "./WealthSubNav";

export interface CreditOverview {
  members: {
    member_id: string;
    display_name: string;
    latest: { bureau: string; report_id: string; report_date: string; score: Score; age_days: number }[];
    open_flags_by_kind: Record<string, number>;
    open_disputes: number;
    reports_in_review: number;
    next_refresh_due: string | null;
  }[];
}

const REPORT_STATE: Record<string, string> = { in_review: "Needs a look", read: "Read" };
const reportState = (s: string) => REPORT_STATE[s] ?? s.replaceAll("_", " ").replace(/^./, (c) => c.toUpperCase());

/** Credit > Overview: latest score and the accounts to check. */
export function CreditOverviewScreen({ overview, accounts }: { overview: CreditOverview; accounts: { member: string; rows: AccountRow[] }[] }) {
  const latest = overview.members.flatMap((m) => m.latest.map((l) => ({ ...l, member: m.display_name })));
  const flags = overview.members.flatMap((m) => Object.entries(m.open_flags_by_kind));
  return (
    <div className="space-y-4">
      <PageHeader title="Credit" />
      <WealthSubNav tab="credit" current="/credit" />
      <p className="text-sm text-fg-secondary">
        Scores from the reports you upload, checked against your own records. Truestead never connects to a bureau and never changes a record for you.
      </p>
      {latest.length === 0 ? (
        <p className="rounded-card border border-line-subtle bg-surface p-4 text-fg-secondary">
          No credit reports yet. Add one from <Link className="text-fg-link underline" href="/credit/reports">Reports</Link>.
        </p>
      ) : (
        <StatGrid
          items={latest.map((l) => ({
            title: overview.members.length > 1 ? `Latest score, ${l.member}` : "Latest score",
            value: scoreText(l.score),
            note: `${bureauLabel(l.bureau)}, ${displayDate(l.report_date)} ${scaleText(l.score)}`.trim(),
            href: `/credit/reports/${l.report_id}`,
            linkLabel: "Open report",
          }))}
        />
      )}
      {accounts.map(({ member, rows }) => (
        <ProtoTable
          key={member}
          caption={overview.members.length > 1 ? `Accounts to check, ${member}` : "Accounts to check"}
          columns={[{ h: "Account on report" }, { h: "Lender" }, { h: "State" }]}
          rows={rows.map((a) => [
            <span key="a">
              {a.bureau_account_type.replaceAll("_", " ")}
              {a.number_masked ? ` ··${a.number_masked.slice(-4)}` : ""}
            </span>,
            a.lender_name,
            <MatchBadge key="s" state={a.match_state} />,
          ])}
          empty="No accounts on the latest report."
        />
      ))}
      {flags.length > 0 ? (
        <SectionCard title="Open things to look at">
          <ul className="space-y-1 text-sm">
            {flags.map(([kind, n]) => (
              <li key={kind}>
                {flagLabel(kind)}: {n}
              </li>
            ))}
          </ul>
        </SectionCard>
      ) : null}
    </div>
  );
}

/** Credit > Reports: reports you added. */
export function CreditReportsScreen({ items }: { items: ReportRow[] }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Credit reports" />
      <WealthSubNav tab="credit" current="/credit/reports" />
      <ProtoTable
        caption="Credit reports you added"
        columns={[{ h: "Bureau" }, { h: "Dated" }, { h: "Score", num: true }, { h: "State" }, { h: "Action" }]}
        rows={items.map((r) => [
          bureauLabel(r.bureau),
          r.report_date ? displayDate(r.report_date) : "Not dated",
          `${scoreText(r.score)} ${scaleText(r.score)}`.trim(),
          <StatusChip key="s" tone={r.state === "in_review" ? "warning" : "neutral"}>{reportState(r.state)}</StatusChip>,
          <Link key="a" className="inline-flex min-h-9 items-center rounded-control border border-line-input px-3 text-sm font-medium hover:bg-surface-sunken" href={`/credit/reports/${r.id}`}>
            Open <span className="sr-only">{bureauLabel(r.bureau)} report</span>
          </Link>,
        ])}
        empty="No reports yet. Upload a bureau report under Documents, then add it here."
      />
      <p className="text-sm text-fg-secondary">
        Add a report by uploading it under <Link className="text-fg-link underline" href="/documents">Documents</Link>.
      </p>
    </div>
  );
}

/** Credit > One report: what to look at, then the accounts on it. */
export function CreditReportScreen({ report, flags, accounts }: { report: ReportDetail; flags: ReactNode; accounts: ReactNode }) {
  return (
    <div className="space-y-4">
      <p>
        <Link className="text-fg-link underline" href="/credit/reports">
          ← All reports
        </Link>
      </p>
      <PageHeader title={`${bureauLabel(report.bureau)}${report.report_date ? `, ${displayDate(report.report_date)}` : ""}`} />
      <WealthSubNav tab="credit" current="/credit/reports" />
      <StatGrid items={[{ title: "Score", value: scoreText(report.score), note: scaleText(report.score) }]} />
      {report.synthetic_only ? (
        <NotAvailableYet>This reader has only been checked against sample reports. Compare the figures with your report.</NotAvailableYet>
      ) : null}
      {!report.reading_check.passed ? <StatusChip tone="warning">What was read did not add up to the report&apos;s own totals, so nothing was recorded</StatusChip> : null}
      {report.uncovered_kinds.length > 0 ? (
        <p className="text-sm text-fg-secondary">Truestead holds no records of these kinds yet, so they cannot be checked: {report.uncovered_kinds.join(", ")}.</p>
      ) : null}
      <SectionCard title="What to look at">{flags}</SectionCard>
      <SectionCard title="Accounts on this report">{accounts}</SectionCard>
    </div>
  );
}

/** Credit > Score history: score at each report date, per bureau. */
export function CreditHistoryScreen({ series }: { series: HistorySeries[] }) {
  const rows = series.flatMap((s) => s.points.map((p) => ({ ...p, bureau: s.bureau, id: `${s.member_id}-${s.bureau}-${p.report_id}` })));
  rows.sort((a, b) => b.report_date.localeCompare(a.report_date));
  return (
    <div className="space-y-4">
      <PageHeader title="Score history" />
      <WealthSubNav tab="credit" current="/credit/history" />
      {series.map((s) => (
        <ScoreHistoryChart key={`${s.member_id}-${s.bureau}`} series={s} hideTable />
      ))}
      <ProtoTable
        caption="Score history"
        columns={[{ h: "Dated" }, { h: "Score", num: true }, { h: "Bureau" }]}
        rows={rows.map((r) => [displayDate(r.report_date), scoreText(r.score), bureauLabel(r.bureau)])}
        empty="No scored reports yet."
      />
      {series.some((s) => s.refresh_overdue) ? <StatusChip tone="warning">A new report is due</StatusChip> : null}
    </div>
  );
}

export interface Enquiry {
  id: string;
  enquiry_date: string;
  lender_name: string;
  purpose: string | null;
  recognised: string;
}

/** Credit > Enquiries: who checked your credit. */
export function CreditEnquiriesScreen({ items }: { items: Enquiry[] }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Enquiries" />
      <WealthSubNav tab="credit" current="/credit/enquiries" />
      <ProtoTable
        caption="Who checked your credit"
        columns={[{ h: "Date" }, { h: "Lender" }, { h: "For" }, { h: "Recognised" }]}
        rows={items.map((e) => [displayDate(e.enquiry_date), e.lender_name, e.purpose ?? "Purpose not shown", e.recognised.replaceAll("_", " ")])}
        empty="No enquiries on your recorded reports."
      />
    </div>
  );
}

export interface Dispute {
  id: string;
  bureau: string;
  raised_on: string;
  status: string;
  reference: string | null;
  resolution_suggested_by_report_id: string | null;
}

/** Credit > Disputes: disputes you raised with a bureau. */
export function CreditDisputesScreen({ items }: { items: Dispute[] }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Disputes" />
      <WealthSubNav tab="credit" current="/credit/disputes" />
      <p className="text-sm text-fg-secondary">Truestead keeps track of disputes you raise with a bureau. It does not file them for you.</p>
      <ProtoTable
        caption="Disputes you raised with a bureau"
        columns={[{ h: "Raised" }, { h: "About" }, { h: "State" }]}
        rows={items.map((d) => [
          displayDate(d.raised_on),
          <span key="a">
            {bureauLabel(d.bureau)}
            {d.reference ? `, reference ${d.reference}` : ""}
          </span>,
          <span key="s">
            {d.status.replaceAll("_", " ")}
            {d.resolution_suggested_by_report_id ? <span className="block text-fg-secondary">A newer report no longer shows this. Confirm it is resolved when you are sure.</span> : null}
          </span>,
        ])}
        empty="No disputes recorded."
      />
      <NotAvailableYet>Raising a dispute and marking one resolved are not available here yet.</NotAvailableYet>
    </div>
  );
}

/** Credit > Suggestions: from your reports. Guidance, not advice. */
export function CreditSuggestionsScreen({ items }: { items: SuggestionRow[] }) {
  return (
    <div className="space-y-4">
      <PageHeader title="Suggestions" />
      <WealthSubNav tab="credit" current="/credit/suggestions" />
      <p className="text-sm text-fg-secondary">Suggestions come from fixed rules over your own reports. They do not predict a score and never name a product.</p>
      <ProtoTable
        caption="Suggestions from your reports"
        columns={[{ h: "Suggestion" }, { h: "Why" }, { h: "Action" }]}
        rows={items.map((s) => [
          s.text,
          <details key="w">
            <summary className="cursor-pointer text-fg-link underline">Why you see this</summary>
            <p className="mt-1">{s.rule_description}</p>
            <ul className="mt-1 list-disc pl-5">
              {s.facts.map((f) => (
                <li key={f.name}>
                  {f.name.replaceAll("_", " ")}: {f.value} ({f.source})
                </li>
              ))}
            </ul>
          </details>,
          <CreditSuggestionActions key="a" id={s.id} label={s.text} />,
        ])}
        empty="No suggestions right now."
      />
    </div>
  );
}
