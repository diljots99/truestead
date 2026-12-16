"use client";

import { BookOpen, PlusCircle, Search } from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { type ReactNode, useEffect, useState } from "react";

import { LiveAlertsBadge } from "@/components/alerts/LiveAlertsBadge";
import { DensityToggle } from "@/components/layout/DensityToggle";
import { ThemeToggle } from "@/components/layout/ThemeToggle";
import { ToastProvider } from "@/components/ui/Toast";
import { matchPattern, matchPlace, PLACES, SCREEN_INTROS } from "@/lib/nav";

import { BottomBar } from "./BottomBar";
import { CommandPalette } from "./CommandPalette";
import { SectionTabs } from "./SectionTabs";
import { useReviewCount } from "./useReviewCount";

const LINK =
  "flex min-h-10 items-center gap-3 rounded-control px-2 text-sm font-medium text-fg-secondary hover:bg-hover hover:text-fg-primary aria-[current=page]:bg-hover aria-[current=page]:text-fg-primary";

/** The new frame (specs/026): 12 places, the current one marked, section tabs, a bottom bar below 1024 px. */
export function NavShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const current = matchPlace(pathname);
  const pattern = matchPattern(pathname);
  const intro = pattern ? SCREEN_INTROS[pattern] : undefined;
  const [paletteOpen, setPaletteOpen] = useState(false);
  const reviewCount = useReviewCount();

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        setPaletteOpen(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <ToastProvider>
    <div className="min-h-screen bg-canvas text-fg-primary lg:grid lg:grid-cols-[var(--ts-size-sidebar)_1fr]">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:absolute focus:left-3 focus:top-3 focus:z-50 focus:rounded-control focus:bg-surface-raised focus:px-3 focus:py-2"
      >
        Skip to content
      </a>
      <aside
        className="hidden border-r border-line-subtle bg-surface p-4 lg:sticky lg:top-0 lg:block lg:h-screen lg:overflow-y-auto print:hidden"
        aria-label="Sidebar"
      >
        <Link href="/" className="mb-4 flex items-center gap-2 px-2 py-2 font-serif text-xl font-semibold">
          <BookOpen aria-hidden="true" className="size-5 text-action-primary" />
          Truestead
        </Link>
        <nav aria-label="Main">
          <ul className="space-y-1">
            {PLACES.map(({ id, label, href, icon: Icon, comingSoon }) => (
              <li key={id}>
                <Link href={href} className={LINK} aria-current={current?.place.id === id ? "page" : undefined}>
                  <Icon aria-hidden="true" className="size-5" />
                  {label}
                  {comingSoon ? <span className="ml-auto text-xs text-fg-muted">Soon</span> : null}
                  {id === "review" && reviewCount ? (
                    <span className="ml-auto rounded-tag bg-selected px-2 text-xs">
                      {reviewCount}
                      <span className="sr-only"> to review</span>
                    </span>
                  ) : null}
                </Link>
              </li>
            ))}
          </ul>
        </nav>
      </aside>
      <div className="flex min-w-0 flex-col pb-16 lg:pb-0">
        <header className="print:hidden sticky top-0 z-10 flex min-h-topbar items-center gap-3 border-b border-line-subtle bg-surface px-4 lg:px-8">
          <span className="font-serif text-lg font-semibold lg:hidden">Truestead</span>
          <span className="flex-1" />
          <button
            type="button"
            onClick={() => setPaletteOpen(true)}
            className="inline-flex min-h-10 items-center gap-2 rounded-control border border-line-input px-3 text-sm text-fg-secondary hover:bg-hover"
          >
            <Search aria-hidden="true" className="size-4" />
            Find anything
            <kbd className="hidden text-xs text-fg-muted sm:inline">Ctrl K</kbd>
          </button>
          <LiveAlertsBadge />
          <DensityToggle />
          <ThemeToggle />
          <Link
            href="/record"
            className="hidden min-h-10 items-center gap-2 rounded-control bg-action-primary px-4 text-sm font-medium text-fg-on-primary hover:bg-action-primary-hover lg:inline-flex"
          >
            <PlusCircle aria-hidden="true" className="size-4" />
            Record
          </Link>
        </header>
        {current && current.place.tabs.length > 1 ? (
          <SectionTabs place={current.place} activeId={current.tab?.id} />
        ) : null}
        <main id="content" tabIndex={-1} className="mx-auto w-full max-w-content flex-1 px-4 py-6 lg:px-8">
          {intro ? <p className="mb-3 text-sm text-fg-secondary">{intro}</p> : null}
          {children}
        </main>
      </div>
      <BottomBar currentId={current?.place.id} reviewCount={reviewCount} />
      <CommandPalette open={paletteOpen} onOpenChange={setPaletteOpen} />
    </div>
    </ToastProvider>
  );
}
