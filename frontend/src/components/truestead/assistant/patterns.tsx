"use client";

import { ExternalLink, Info, Lightbulb } from "lucide-react";
import Link from "next/link";
import { type ReactNode, useId } from "react";

import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Display";
import { cn } from "@/lib/cn";

/** Message list. `role="log"` is polite by default, so new answers are announced once, when complete. */
export function Conversation({ label = "Conversation", children }: { label?: string; children: ReactNode }) {
  return (
    <div role="log" aria-label={label} className="grid gap-4">
      {children}
    </div>
  );
}

/** The owner's message: right-aligned plain text. */
export function UserMessage({ children }: { children: ReactNode }) {
  return <p className="max-w-prose justify-self-end rounded-card bg-selected px-3 py-2 text-fg-primary">{children}</p>;
}

/** One answer: a labelled article, left-aligned on the surface colour. */
export function AnswerMessage({ children }: { children: ReactNode }) {
  const id = useId();
  return (
    <article aria-labelledby={id} className="max-w-prose rounded-card border border-line-subtle bg-surface p-4">
      <h3 id={id} className="sr-only">
        Answer
      </h3>
      <div className="grid gap-3">{children}</div>
    </article>
  );
}

/** "I read this as: ..." Every answer starts with how the question was understood, and lets it be edited. */
export function InterpretationLine({ reading, onEdit }: { reading: string; onEdit?: () => void }) {
  return (
    <p className="text-sm text-fg-secondary">
      <span className="font-medium">I read this as:</span> {reading}{" "}
      {onEdit ? (
        <button type="button" onClick={onEdit} className="text-fg-link underline hover:text-fg-link-hover">
          Change this
        </button>
      ) : null}
    </p>
  );
}

/** A figure in an answer as a real link to its computation and records. Never points outside Truestead. */
export function Citation({ href, children }: { href: string; children: ReactNode }) {
  return (
    <Link
      href={href}
      className="inline-flex items-center gap-1 rounded-badge border border-line-default bg-surface-sunken px-2 text-sm text-fg-link hover:text-fg-link-hover"
    >
      {children}
      <ExternalLink aria-hidden="true" className="size-3" />
    </Link>
  );
}

/** Sources list that follows an answer. */
export function Sources({ items }: { items: { href: string; label: string }[] }) {
  return (
    <section aria-label="Sources" className="text-sm">
      <h4 className="font-medium">Sources</h4>
      <ul className="mt-1 grid gap-1">
        {items.map((item) => (
          <li key={item.href}>
            <Link href={item.href} className="text-fg-link underline hover:text-fg-link-hover">
              {item.label}
            </Link>
          </li>
        ))}
      </ul>
    </section>
  );
}

/** "That is not in your data": neutral, names what is missing and the range covered. Never an error. */
export function NotInTheData({ missing, covered }: { missing: string; covered: string }) {
  return (
    <div role="note" className="flex gap-2 rounded-control border border-info-border bg-info-bg p-3 text-sm text-info-fg">
      <Info aria-hidden="true" className="mt-0.5 size-4 shrink-0" />
      <p>
        <span className="font-medium">That is not in your data.</span> {missing} Your records cover {covered}.
      </p>
    </div>
  );
}

/** Where the answer was worked out. */
export function ProcessingLabel({ provider }: { provider?: string }) {
  return (
    <p className="flex items-center gap-1 text-xs text-fg-secondary">
      <Info aria-hidden="true" className="size-3.5" />
      {provider ? `Answered by ${provider} (names masked)` : "Answered on your server"}
    </p>
  );
}

/** Declined action: the assistant is read-only and points to where the owner can act. */
export function DeclinedAction({ what, href, where }: { what: string; href: string; where: string }) {
  return (
    <p className="text-sm">
      I can only read your records, so I cannot {what}. You can do it yourself in{" "}
      <Link href={href} className="text-fg-link underline hover:text-fg-link-hover">
        {where}
      </Link>
      .
    </p>
  );
}

/** Instead of guessing, offer 2 to 4 options. Radio semantics: one choice. */
export function ClarifyingQuestion({
  question,
  options,
  onChoose,
}: {
  question: string;
  options: string[];
  onChoose: (option: string) => void;
}) {
  const id = useId();
  return (
    <div role="group" aria-labelledby={id} className="grid gap-2">
      <p id={id} className="text-sm font-medium">
        {question}
      </p>
      <div className="flex flex-wrap gap-2">
        {options.map((option) => (
          <Button key={option} variant="secondary" size="compact" onClick={() => onChoose(option)}>
            {option}
          </Button>
        ))}
      </div>
    </div>
  );
}

const SOURCE_NAMES = { rule: "Rule", reader: "Reader", assistant: "Assistant" } as const;

/** A suggested value. Nothing is posted until the owner accepts (constitution VI). */
export function SuggestionAwaitingConfirmation({
  value,
  source,
  confidence,
  onAccept,
  onChange,
  className,
}: {
  value: string;
  source: keyof typeof SOURCE_NAMES;
  confidence: "high" | "medium" | "low";
  onAccept: () => void;
  onChange: () => void;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-wrap items-center gap-2 rounded-control border border-line-default p-2", className)}>
      <Badge tone="info" icon={<Lightbulb className="size-3" />}>
        Suggested
      </Badge>
      <span className="text-sm">
        {value} <span className="text-fg-secondary">from {SOURCE_NAMES[source]}, {confidence} confidence</span>
      </span>
      <Button size="compact" onClick={onAccept}>
        Accept
      </Button>
      <Button size="compact" variant="secondary" onClick={onChange}>
        Change
      </Button>
    </div>
  );
}
