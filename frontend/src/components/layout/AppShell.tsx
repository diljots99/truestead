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
} from "lucide-react";

import { LiveAlertsBadge } from "@/components/alerts/LiveAlertsBadge";

import { ThemeToggle } from "./ThemeToggle";

const NAV = [
  { href: "/", label: "At a glance", icon: Gauge },
  { href: "/net-worth", label: "Net worth", icon: Wallet },
  { href: "/health-score", label: "Health score", icon: Gauge },
  { href: "/goals", label: "Goals", icon: Target },
  { href: "/properties", label: "Properties", icon: Building2 },
  { href: "/cash-flow", label: "What you saved", icon: Coins },
  { href: "/forecast", label: "Forecast", icon: LineChart },
  { href: "/tax", label: "Tax planner", icon: Calculator },
  { href: "/accounts", label: "Accounts", icon: Landmark },
  { href: "/cards", label: "Credit cards", icon: CreditCard },
  { href: "/investments", label: "Investments", icon: TrendingUp },
  { href: "/loans", label: "Loans", icon: HandCoins },
  { href: "/assets", label: "Assets", icon: Package },
  { href: "/warranties", label: "Warranties", icon: ShieldCheck },
  { href: "/optimizer", label: "Prepay loans", icon: Scale },
  { href: "/dues", label: "What is due", icon: CalendarCheck },
  { href: "/upcoming", label: "Coming up", icon: CalendarClock },
  { href: "/obligations", label: "Bills and payments", icon: Receipt },
  { href: "/subscriptions", label: "Subscriptions", icon: Repeat },
  { href: "/documents", label: "Documents", icon: FolderOpen },
  { href: "/imports", label: "Statements", icon: FileText },
  { href: "/transfers", label: "Transfers", icon: ArrowLeftRight },
  { href: "/insurance", label: "Insurance", icon: ShieldCheck },
  { href: "/credit", label: "Credit", icon: Gauge },
  { href: "/coverage", label: "Coverage", icon: CalendarRange },
  { href: "/people", label: "People", icon: Users },
  { href: "/record", label: "Record", icon: PlusCircle },
  { href: "/review", label: "Review", icon: ListChecks },
  { href: "/triage", label: "Categorise", icon: Tags },
  { href: "/rules", label: "Rules", icon: Wand2 },
  { href: "/budgets", label: "Budgets", icon: PiggyBank },
  { href: "/insights", label: "Insights", icon: BarChart3 },
  { href: "/upi", label: "UPI", icon: QrCode },
  { href: "/alerts", label: "Alerts", icon: Bell },
  { href: "/recurring", label: "Recurring", icon: CalendarClock },
  { href: "/journal", label: "Journal", icon: NotebookPen },
  { href: "/settings/accounts", label: "Transfer matching", icon: SlidersHorizontal },
  { href: "/settings/notifications", label: "Reminders", icon: Bell },
  { href: "/settings/categorisation", label: "Categorisation", icon: SlidersHorizontal },
  { href: "/settings/vault", label: "Document vault", icon: Archive },
  { href: "/settings/mailboxes", label: "Mailboxes", icon: Mail },
  { href: "/settings/readers", label: "Statement readers", icon: BookMarked },
  { href: "/settings/assistant", label: "Assistant access", icon: Bot },
  { href: "/settings/periods", label: "Month locking", icon: Lock },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/settings/sharing", label: "Share your totals", icon: Share2 },
  { href: "/reports/categories", label: "By category", icon: BarChart3 },
  { href: "/trial-balance", label: "Trial balance", icon: Scale },
] as const;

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
      <aside className="hidden border-r border-line-subtle bg-surface p-4 lg:block" aria-label="Sidebar">
        <Link href="/" className="mb-4 flex items-center gap-2 px-2 py-2 font-serif text-xl font-semibold">
          <BookOpen aria-hidden="true" className="size-5 text-action-primary" />
          Truestead
        </Link>
        <nav aria-label="Main">
          <ul className="space-y-1">
            {NAV.map(({ href, label, icon: Icon }) => (
              <li key={href}>
                <Link
                  href={href}
                  className="flex min-h-10 items-center gap-3 rounded-control px-2 text-sm font-medium text-fg-secondary hover:bg-hover hover:text-fg-primary"
                >
                  <Icon aria-hidden="true" className="size-5" />
                  {label}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </aside>
      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-10 flex min-h-topbar items-center gap-3 border-b border-line-subtle bg-surface px-4 lg:px-8">
          <span className="font-serif text-lg font-semibold lg:hidden">Truestead</span>
          <span className="flex-1" />
          <LiveAlertsBadge />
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
