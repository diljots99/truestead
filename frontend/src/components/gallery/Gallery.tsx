"use client";

import { Download, Plus } from "lucide-react";
import { type ReactNode, useState } from "react";

import { Money } from "@/components/Money";
import { Alert } from "@/components/ui/Alert";
import { Button, IconButton } from "@/components/ui/Button";
import { Combobox } from "@/components/ui/Combobox";
import { Avatar, Badge, Card } from "@/components/ui/Display";
import { EmptyState } from "@/components/ui/EmptyState";
import { Input, Textarea } from "@/components/ui/Input";
import { Breadcrumbs } from "@/components/ui/Layout";
import { Dialog, Drawer, Popover, Tooltip } from "@/components/ui/Overlays";
import { Select } from "@/components/ui/Select";
import { Checkbox, RadioGroup, Switch } from "@/components/ui/Selection";
import { Skeleton } from "@/components/ui/Skeleton";
import { type Column, DataTable } from "@/components/ui/table/DataTable";
import { Tabs } from "@/components/ui/Tabs";
import { ToastProvider, useToast } from "@/components/ui/Toast";
import { FactStatusBadge } from "@/components/ledger/FactStatusBadge";
import { FactStatusHistory } from "@/components/truestead/FactStatusHistory";
import { Freshness } from "@/components/truestead/Freshness";
import {
  AnswerMessage,
  Citation,
  ClarifyingQuestion,
  Conversation,
  DeclinedAction,
  InterpretationLine,
  NotInTheData,
  ProcessingLabel,
  Sources,
  SuggestionAwaitingConfirmation,
  UserMessage,
} from "@/components/truestead/assistant/patterns";

/** Synthetic rows only: the gallery never shows real financial data. */
const ROWS = [
  { id: "r1", payee: "Sample grocer", amount: "−₹450.00" },
  { id: "r2", payee: "Sample landlord", amount: "−₹20,000.00" },
];
const COLUMNS: Column<(typeof ROWS)[number]>[] = [
  { key: "payee", header: "Payee", render: (r) => r.payee, sortable: true },
  { key: "amount", header: "Amount", render: (r) => r.amount, numeric: true },
];

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section aria-labelledby={`g-${title}`} className="grid gap-3">
      <h2 id={`g-${title}`} className="font-serif text-xl font-semibold">
        {title}
      </h2>
      <div className="flex flex-wrap items-start gap-4">{children}</div>
    </section>
  );
}

function ToastDemo() {
  const { toast } = useToast();
  return <Button onClick={() => toast("Expense recorded")}>Show a toast</Button>;
}

/**
 * Every component in its states. Theme and density follow the topbar toggles, so reviewers (and the
 * Playwright and axe checks) see each component in light, dark, comfortable and compact.
 */
export function Gallery() {
  const [dialog, setDialog] = useState(false);
  const [drawer, setDrawer] = useState(false);
  const [category, setCategory] = useState<string | null>(null);
  const [sort, setSort] = useState<{ key: string; direction: "ascending" | "descending" }>({
    key: "payee",
    direction: "ascending",
  });
  return (
    <ToastProvider>
      <div className="grid gap-8">
        <h1 className="font-serif text-3xl font-semibold">Design system gallery</h1>
        <Breadcrumbs items={[{ label: "Home", href: "/" }, { label: "Design system" }]} />

        <Section title="Buttons">
          <Button>Record expense</Button>
          <Button variant="secondary">Cancel</Button>
          <Button variant="danger">Delete entry</Button>
          <Button variant="ghost">Show details</Button>
          <Button disabled>Disabled</Button>
          <Button loading>Saving</Button>
          <Button size="compact">Compact</Button>
          <IconButton label="Download" icon={<Download className="size-5" />} />
          <IconButton label="Add" variant="secondary" icon={<Plus className="size-5" />} />
        </Section>

        <Section title="Fields">
          <div className="grid w-72 gap-4">
            <Input label="Payee" hint="As it appears on the statement" />
            <Input label="Amount" money defaultValue="450.00" />
            <Input label="Date" error="Enter a date like 30 Nov 2026." defaultValue="30/13/2026" />
            <Input label="Locked field" disabled defaultValue="Read only" />
            <Textarea label="Note" />
            <Select label="Account" options={[{ value: "a", label: "Sample savings" }, { value: "b", label: "Sample wallet" }]} />
            <Combobox
              label="Category"
              value={category}
              onChange={setCategory}
              options={[{ value: "food", label: "Food" }, { value: "fuel", label: "Fuel" }, { value: "rent", label: "Rent" }]}
            />
          </div>
          <div className="grid gap-4">
            <Checkbox label="Remind me before due dates" hint="By email" />
            <RadioGroup
              legend="Tax regime"
              defaultValue="new"
              options={[{ value: "old", label: "Old" }, { value: "new", label: "New" }]}
            />
            <Switch label="Weekly summary" />
          </div>
        </Section>

        <Section title="Badges, cards and avatars">
          <Badge>Draft</Badge>
          <Badge tone="success">Paid</Badge>
          <Badge tone="warning">Due soon</Badge>
          <Badge tone="danger">Overdue</Badge>
          <Badge tone="info">Estimate</Badge>
          <Avatar name="Asha Rao" />
          <Card>A card holds one group of related content.</Card>
        </Section>

        <Section title="Money and proof">
          <Money value={{ amount: "500.00", currency: "INR" }} flow="in" />
          <Money value={{ amount: "450.00", currency: "INR" }} flow="out" />
          <Money value={{ amount: "12345678.9", currency: "INR" }} />
          <Money value={{ amount: "1234567.89", currency: "INR" }} compact />
          <Money value={null} reason="no statement yet" />
          <FactStatusBadge status="Verified" />
          <FactStatusBadge status="Derived" />
          <FactStatusBadge status="Inferred" />
          <FactStatusBadge status="Unknown" />
          <FactStatusHistory status="Verified" history={[{ status: "Inferred", on: "2026-11-02" }, { status: "Verified", on: "2026-11-30" }]} />
          <Freshness asOf="2026-11-30" today="2026-12-05" />
          <Freshness asOf="2026-10-01" today="2026-12-05" />
        </Section>

        <Section title="Feedback">
          <div className="grid w-full max-w-xl gap-3">
            <Alert tone="info" title="Estimate">This figure is a projection, not a record.</Alert>
            <Alert tone="success" title="Saved" />
            <Alert tone="warning" title="Statement is old">The last checked statement is 40 days old.</Alert>
            <Alert tone="danger" title="Could not save" live>Check your connection and try again.</Alert>
            <Skeleton label="Loading entries" rows={2} />
            <EmptyState title="No entries yet" body="Record your first expense to see it here." action={<Button>Record expense</Button>} />
          </div>
        </Section>

        <Section title="Table">
          <div className="w-full max-w-xl">
            <DataTable
              caption="Sample entries"
              columns={COLUMNS}
              rows={ROWS}
              rowKey={(r) => r.id}
              sort={sort}
              onSortChange={(key, direction) => setSort({ key, direction })}
              pagination={{ hasPrevious: false, hasNext: true, onPrevious: () => {}, onNext: () => {} }}
            />
          </div>
        </Section>

        <Section title="Overlays and navigation">
          <Button variant="secondary" onClick={() => setDialog(true)}>Open dialog</Button>
          <Button variant="secondary" onClick={() => setDrawer(true)}>Open drawer</Button>
          <Popover label="Details" trigger={<Button variant="secondary">Open popover</Button>}>Secondary detail goes here.</Popover>
          <Tooltip content="₹12,34,567.89"><Button variant="secondary">Hover or focus me</Button></Tooltip>
          <ToastDemo />
          <Dialog open={dialog} onOpenChange={setDialog} title="Delete entry" description="This cannot be undone." footer={<Button variant="danger" onClick={() => setDialog(false)}>Delete entry</Button>}>
            <p>Sample dialog body.</p>
          </Dialog>
          <Drawer open={drawer} onOpenChange={setDrawer} title="Entry details">
            <p>Sample drawer body.</p>
          </Drawer>
          <div className="w-full">
            <Tabs label="Sample views" tabs={[{ id: "one", label: "Overview" }, { id: "two", label: "History", count: 2 }]} render={(id) => <p>{id === "one" ? "Overview panel" : "History panel"}</p>} />
          </div>
        </Section>

        <Section title="Assistant patterns">
          <div className="w-full max-w-xl">
            <Conversation>
              <UserMessage>How much did I spend on groceries in November?</UserMessage>
              <AnswerMessage>
                <InterpretationLine reading="Groceries, 1–30 Nov 2026, whole household" onEdit={() => {}} />
                <p>You spent <Citation href="/entries">₹8,430.00</Citation> across 12 entries.</p>
                <Sources items={[{ href: "/entries", label: "Grocery entries, Nov 2026" }]} />
                <ProcessingLabel />
              </AnswerMessage>
              <AnswerMessage>
                <NotInTheData missing="There are no travel entries." covered="1 Apr to 30 Nov 2026" />
              </AnswerMessage>
              <AnswerMessage>
                <DeclinedAction what="pay that bill" href="/obligations" where="Bills and payments" />
                <ClarifyingQuestion question="Which month?" options={["November", "October"]} onChoose={() => {}} />
                <SuggestionAwaitingConfirmation value="Groceries" source="rule" confidence="high" onAccept={() => {}} onChange={() => {}} />
              </AnswerMessage>
            </Conversation>
          </div>
        </Section>
      </div>
    </ToastProvider>
  );
}
