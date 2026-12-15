import {
  CalendarClock,
  Building2,
  FolderOpen,
  Gauge,
  Landmark,
  ListChecks,
  ListOrdered,
  Receipt,
  Settings,
  Target,
  Users,
  Wallet,
} from "lucide-react";

import type { Place } from "./types";

/** The 12 places of the new design (specs/026 FR-001). Record is a button beside them, not a place. */
export const PLACES: readonly Place[] = [
  { id: "home", label: "Home", href: "/", icon: Gauge, tabs: [
    { id: "glance", label: "Overview", href: "/" },
    { id: "full-picture", label: "Full picture", href: "/full-picture" },
    { id: "net-worth", label: "Net worth", href: "/net-worth" },
    { id: "health", label: "Health score", href: "/health-score" },
    { id: "saved", label: "What you saved", href: "/cash-flow" },
    { id: "insights", label: "Insights", href: "/insights" },
  ] },
  { id: "review", label: "To review", href: "/review", icon: ListChecks, intro: "One place for everything that needs your decision.", tabs: [
    { id: "review", label: "Review", href: "/review" },
    { id: "categorise", label: "Categorise", href: "/triage" },
    { id: "transfers", label: "Transfers", href: "/transfers" },
    { id: "statements", label: "Statements", href: "/coverage" },
    { id: "imports", label: "Imports", href: "/imports" },
  ] },
  { id: "transactions", label: "Transactions", href: "/transactions", icon: ListOrdered, intro: "Search, filter and fix anything that moved.", tabs: [
    { id: "all", label: "All", href: "/transactions" },
    { id: "split", label: "Split", href: "/record/split" },
  ] },
  { id: "accounts", label: "Accounts and debts", href: "/accounts", icon: Landmark, intro: "What you hold and what you owe, in one place.", tabs: [
    { id: "accounts", label: "Accounts", href: "/accounts" },
    { id: "cards", label: "Cards", href: "/cards" },
    { id: "loans", label: "Loans", href: "/loans" },
    { id: "payroll", label: "Payslips", href: "/payroll" },
  ] },
  { id: "bills", label: "Bills", href: "/upcoming", icon: CalendarClock, intro: "What you owe to billers, and every detail of each bill. Payments are recorded separately.", tabs: [
    { id: "due", label: "To pay", href: "/upcoming" },
    { id: "paid", label: "Paid", href: "/upcoming/paid" },
    { id: "all", label: "All bills", href: "/upcoming/all" },
    { id: "repeating", label: "Repeating", href: "/recurring" },
    { id: "subscriptions", label: "Subscriptions", href: "/subscriptions" },
    { id: "calendar", label: "Calendar", href: "/upcoming/calendar" },
    { id: "alerts", label: "Alerts and reminders", href: "/alerts" },
    { id: "cards", label: "Card bills due", href: "/dues" },
  ] },
  { id: "payments", label: "Payments", href: "/payments", icon: Receipt, intro: "Money that left to settle bills. Open one to see which bills it covered.", tabs: [
    { id: "all", label: "All payments", href: "/payments" },
    { id: "new", label: "New payment", href: "/payments/new" },
  ] },
  { id: "property", label: "Property", href: "/property", icon: Building2, intro: "Properties, tenants, rent, deposits, utilities, repairs and appliances.", tabs: [
    { id: "overview", label: "Overview", href: "/property" },
    { id: "properties", label: "Properties", href: "/properties" },
    { id: "tenants", label: "Tenants", href: "/property/tenants" },
    { id: "rent", label: "Rent collection", href: "/property/rent" },
    { id: "deposits", label: "Security deposits", href: "/property/deposits" },
    { id: "utilities", label: "Utilities and meters", href: "/property/utilities" },
    { id: "tenant-bills", label: "Tenant bills", href: "/property/tenant-bills" },
    { id: "repairs", label: "Repairs", href: "/property/repairs" },
    { id: "appliances", label: "Appliances", href: "/property/appliances" },
    { id: "staff", label: "Staff and vendors", href: "/staff" },
  ] },
  { id: "plan", label: "Plan", href: "/budgets", icon: Target, intro: "Budgets, goals, forecast and tax.", tabs: [
    { id: "budgets", label: "Budgets", href: "/budgets" },
    { id: "goals", label: "Goals", href: "/goals" },
    { id: "forecast", label: "Forecast", href: "/forecast" },
    { id: "optimizer", label: "Prepayment", href: "/optimizer" },
    { id: "tax", label: "Tax", href: "/tax" },
  ] },
  { id: "wealth", label: "Wealth and cover", href: "/investments", icon: Wallet, intro: "Investments, property and the policies that protect them.", tabs: [
    { id: "investments", label: "Investments", href: "/investments" },
    { id: "assets", label: "Assets", href: "/assets" },
    { id: "vehicles", label: "Vehicles", href: "/assets/vehicles" },
    { id: "insurance", label: "Insurance", href: "/insurance" },
    { id: "credit", label: "Credit", href: "/credit" },
    { id: "warranties", label: "Warranties", href: "/warranties" },
  ] },
  { id: "records", label: "Records", href: "/documents", icon: FolderOpen, intro: "Documents, reports and the books behind them.", tabs: [
    { id: "documents", label: "Documents", href: "/documents" },
    { id: "reports", label: "Reports", href: "/reports" },
    { id: "ledger", label: "General ledger", href: "/general-ledger" },
    { id: "journal", label: "Journal", href: "/journal" },
    { id: "books", label: "Trial balance", href: "/trial-balance" },
  ] },
  { id: "people", label: "People", href: "/people", icon: Users, intro: "Who is in the household, who you pay, and how lines get categorised.", tabs: [
    { id: "household", label: "Household", href: "/people" },
    { id: "payees", label: "Payees", href: "/payees" },
    { id: "rules", label: "Rules", href: "/rules" },
  ] },
  { id: "settings", label: "Settings", href: "/settings", icon: Settings, intro: "Preferences and safeguards.", tabs: [
    { id: "overview", label: "Overview", href: "/settings" },
    { id: "matching", label: "Transfer matching", href: "/settings/accounts" },
    { id: "notifications", label: "Reminders", href: "/settings/notifications" },
    { id: "categorisation", label: "Categorisation", href: "/settings/categorisation" },
    { id: "vault", label: "Document vault", href: "/settings/vault" },
    { id: "mailboxes", label: "Mailboxes", href: "/settings/mailboxes" },
    { id: "sharing", label: "Share your totals", href: "/settings/sharing" },
    { id: "design", label: "New design", href: "/settings/design" },
  ] },
];

