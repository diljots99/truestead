import Link from "next/link";
import type { ReactNode } from "react";
import {
  Building2,
  Archive,
  ArrowLeftRight,
  BookOpen,
  Bell,
  BarChart3,
  PiggyBank,
  QrCode,
  Tags,
  Wand2,
  CalendarCheck,
  CalendarClock,
  CalendarRange,
  CreditCard,
  HandCoins,
  FileText,
  FolderOpen,
  Mail,
  Bot,
  BookMarked,
  Landmark,
  ListChecks,
  Lock,
  NotebookPen,
  PlusCircle,
  Receipt,
  ScrollText,
  Banknote,
  ListOrdered,
  Calculator,
  Repeat,
  Scale,
  SlidersHorizontal,
  TrendingUp,
  Users,
  Gauge,
  LineChart,
  Wallet,
  Coins,
  Share2,
  Package,
  ShieldCheck,
  Target,
  Contact,
  type LucideIcon,
} from "lucide-react";

import { LiveAlertsBadge } from "@/components/alerts/LiveAlertsBadge";

import { DensityToggle } from "./DensityToggle";
import { ThemeToggle } from "./ThemeToggle";

type NavItem = { href: string; label: string; icon: LucideIcon };
type NavGroup = { id: string; title: string; items: readonly NavItem[]; collapsed?: boolean };

/** Sidebar links, grouped by what the person is doing (plain words, sentence case). */
const NAV_GROUPS: readonly NavGroup[] = [
  {
    id: "overview",
    title: "Overview",
    items: [
      { href: "/", label: "At a glance", icon: Gauge },
      { href: "/net-worth", label: "Net worth", icon: Wallet },
      { href: "/health-score", label: "Health score", icon: Gauge },
      { href: "/cash-flow", label: "What you saved", icon: Coins },
      { href: "/insights", label: "Insights", icon: BarChart3 },
    ],
  },
  {
    id: "money",
    title: "Money",
    items: [
      { href: "/accounts", label: "Accounts", icon: Landmark },
      { href: "/transactions", label: "Transactions", icon: ListOrdered },
      { href: "/cards", label: "Credit cards", icon: CreditCard },
      { href: "/loans", label: "Loans", icon: HandCoins },
      { href: "/payroll", label: "Payroll", icon: Banknote },
      { href: "/investments", label: "Investments", icon: TrendingUp },
      { href: "/transfers", label: "Transfers", icon: ArrowLeftRight },
    ],
  },
  {
    id: "bills",
    title: "Bills and dues",
    items: [
      { href: "/dues", label: "What is due", icon: CalendarCheck },
      { href: "/upcoming", label: "Coming up", icon: CalendarClock },
      { href: "/obligations", label: "Bills and payments", icon: Receipt },
      { href: "/subscriptions", label: "Subscriptions", icon: Repeat },
      { href: "/recurring", label: "Recurring", icon: CalendarClock },
      { href: "/alerts", label: "Alerts", icon: Bell },
    ],
  },
  {
    id: "plan",
    title: "Plan ahead",
    items: [
      { href: "/goals", label: "Goals", icon: Target },
      { href: "/forecast", label: "Forecast", icon: LineChart },
      { href: "/budgets", label: "Budgets", icon: PiggyBank },
      { href: "/tax", label: "Tax planner", icon: Calculator },
      { href: "/optimizer", label: "Prepay loans", icon: Scale },
    ],
  },
  {
    id: "protect",
    title: "Own and protect",
    items: [
      { href: "/properties", label: "Properties", icon: Building2 },
      { href: "/assets", label: "Assets", icon: Package },
      { href: "/warranties", label: "Warranties", icon: ShieldCheck },
      { href: "/insurance", label: "Insurance", icon: ShieldCheck },
      { href: "/coverage", label: "Coverage", icon: CalendarRange },
      { href: "/credit", label: "Credit", icon: Gauge },
    ],
  },
  {
    id: "daily",
    title: "Day to day",
    items: [
      { href: "/record", label: "Record", icon: PlusCircle },
      { href: "/review", label: "Review", icon: ListChecks },
      { href: "/triage", label: "Categorise", icon: Tags },
      { href: "/rules", label: "Rules", icon: Wand2 },
      { href: "/upi", label: "UPI", icon: QrCode },
      { href: "/people", label: "Household members", icon: Users },
      { href: "/payees", label: "People you pay", icon: Contact },
      { href: "/journal", label: "Journal", icon: NotebookPen },
    ],
  },
  {
    id: "records",
    title: "Records and reports",
    items: [
      { href: "/documents", label: "Documents", icon: FolderOpen },
      { href: "/imports", label: "Statements", icon: FileText },
      { href: "/reports", label: "Reports", icon: FileText },
      { href: "/reports/categories", label: "By category", icon: BarChart3 },
      { href: "/general-ledger", label: "General ledger", icon: ScrollText },
      { href: "/trial-balance", label: "Trial balance", icon: Scale },
    ],
  },
  {
    id: "settings",
    title: "Settings",
    collapsed: true,
    items: [
      { href: "/settings/accounts", label: "Transfer matching", icon: SlidersHorizontal },
      { href: "/settings/notifications", label: "Reminders", icon: Bell },
      { href: "/settings/categorisation", label: "Categorisation", icon: SlidersHorizontal },
      { href: "/settings/vault", label: "Document vault", icon: Archive },
      { href: "/settings/mailboxes", label: "Mailboxes", icon: Mail },
      { href: "/settings/readers", label: "Statement readers", icon: BookMarked },
      { href: "/settings/assistant", label: "Assistant access", icon: Bot },
      { href: "/settings/periods", label: "Month locking", icon: Lock },
      { href: "/settings/sharing", label: "Share your totals", icon: Share2 },
      { href: "/settings/design", label: "New design", icon: Wand2 },
    ],
  },
];

const LINK_CLASS =
  "flex min-h-10 items-center gap-3 rounded-control px-2 text-sm font-medium text-fg-secondary hover:bg-hover hover:text-fg-primary";

function NavLinks({ items }: { items: readonly NavItem[] }) {
  return (
    <ul className="space-y-1">
      {items.map(({ href, label, icon: Icon }) => (
        <li key={href}>
          <Link href={href} className={LINK_CLASS}>
            <Icon aria-hidden="true" className="size-5" />
            {label}
          </Link>
        </li>
      ))}
    </ul>
  );
}

/** The Django admin is a development tool; production builds do not show a link to it. */
const SHOW_ADMIN_LINK = process.env.NODE_ENV !== "production";

const GROUP_TITLE_CLASS = "px-2 text-xs font-semibold text-fg-muted";
/** Sidebar + topbar navigation (design-system/components.md "Sidebar + Topbar navigation"). */
export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="min-h-screen bg-canvas text-fg-primary lg:grid lg:grid-cols-[var(--ts-size-sidebar)_1fr]">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded-control focus:bg-surface-raised focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <aside className="hidden border-r border-line-subtle bg-surface p-4 lg:sticky lg:top-0 lg:block lg:h-screen lg:overflow-y-auto" aria-label="Sidebar">
        <Link href="/" className="mb-4 flex items-center gap-2 px-2 py-2 font-serif text-xl font-semibold">
          <BookOpen aria-hidden="true" className="size-5 text-action-primary" />
          Truestead
        </Link>
        <nav aria-label="Main" className="space-y-5">
          {NAV_GROUPS.map((group) =>
            group.collapsed ? (
              <details key={group.id} className="group">
                <summary className={`${GROUP_TITLE_CLASS} cursor-pointer list-none py-1`}>{group.title}</summary>
                <div className="mt-1">
                  <NavLinks items={group.items} />
                  {SHOW_ADMIN_LINK ? (
                    // A full page load: the admin is a Django page, not part of this app.
                    <a href="/admin/" className={LINK_CLASS}>
                      <ShieldCheck aria-hidden="true" className="size-5" />
                      Django admin (development)
                    </a>
                  ) : null}
                </div>
              </details>
            ) : (
              <section key={group.id} aria-labelledby={`nav-${group.id}`}>
                <h2 id={`nav-${group.id}`} className={`${GROUP_TITLE_CLASS} mb-1`}>
                  {group.title}
                </h2>
                <NavLinks items={group.items} />
              </section>
            ),
          )}
        </nav>
      </aside>
      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-10 flex min-h-topbar items-center gap-3 border-b border-line-subtle bg-surface px-4 lg:px-8">
          <span className="font-serif text-lg font-semibold lg:hidden">Truestead</span>
          <span className="flex-1" />
          <LiveAlertsBadge />
          <DensityToggle />
          <ThemeToggle />
          <Link
            href="/record"
            className="inline-flex min-h-10 items-center gap-2 rounded-control bg-action-primary px-4 text-sm font-medium text-fg-on-primary hover:bg-action-primary-hover"
          >
            <PlusCircle aria-hidden="true" className="size-4" />
            Record
          </Link>
        </header>
        <main id="content" tabIndex={-1} className="mx-auto w-full max-w-content flex-1 px-4 py-6 lg:px-8">
          {children}
        </main>
        <footer className="border-t border-line-subtle px-4 py-4 text-xs text-fg-muted lg:px-8">
          Truestead by Diljot Singh · Open source (MIT)
        </footer>
      </div>
    </div>
  );
}
