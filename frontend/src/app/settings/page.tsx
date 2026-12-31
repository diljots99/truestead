import type { Metadata } from "next";
import Link from "next/link";

import { PageHeader } from "@/components/ui/Page";

export const metadata: Metadata = { title: "Settings" };

const CARDS: { title: string; body: string; links: { label: string; href: string }[] }[] = [
  {
    title: "Month locking",
    body: "A locked month can't be changed.",
    links: [{ label: "Lock or unlock months", href: "/settings/periods" }],
  },
  {
    title: "Share your totals",
    body: "A password-protected, read-only page showing totals only.",
    links: [{ label: "Manage the link", href: "/settings/sharing" }],
  },
  {
    title: "Appearance",
    body: "Light or dark, and how tight the rows are. Both are in the top bar; the new design switch is here.",
    links: [{ label: "New design", href: "/settings/design" }],
  },
  {
    title: "Reminders and categorising",
    body: "When reminders are sent, and how lines get a category.",
    links: [
      { label: "Reminders", href: "/settings/notifications" },
      { label: "Categorisation", href: "/settings/categorisation" },
      { label: "Transfer matching", href: "/settings/accounts" },
    ],
  },
  {
    title: "Connections and readers",
    body: "Mailboxes, statement readers, the document vault and assistant access.",
    links: [
      { label: "Mailboxes", href: "/settings/mailboxes" },
      { label: "Statement readers", href: "/settings/readers" },
      { label: "Reading with AI", href: "/settings/ai-reading" },
      { label: "Document vault", href: "/settings/vault" },
      { label: "Assistant access", href: "/settings/assistant" },
    ],
  },
  {
    title: "Assets and credit",
    body: "Reminders for warranties and value reviews, and for credit reports.",
    links: [
      { label: "Assets", href: "/settings/assets" },
      { label: "Credit", href: "/settings/credit" },
    ],
  },
];

export default function SettingsPage() {
  return (
    <div className="space-y-4">
      <PageHeader title="Settings" description="Preferences and safeguards." />
      <div className="grid gap-3 md:grid-cols-2">
        {CARDS.map((c) => (
          <section key={c.title} aria-label={c.title} className="space-y-2 rounded-card border border-line-subtle bg-surface p-4">
            <h2 className="text-base font-semibold">{c.title}</h2>
            <p className="text-sm text-fg-secondary">{c.body}</p>
            <ul className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
              {c.links.map((l) => (
                <li key={l.href}>
                  <Link href={l.href} className="text-fg-link underline hover:text-fg-link-hover">
                    {l.label}
                  </Link>
                </li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
