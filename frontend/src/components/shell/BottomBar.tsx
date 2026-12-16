"use client";

import { CalendarClock, Gauge, ListChecks, MoreHorizontal, PlusCircle } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

import type { PlaceId } from "@/lib/nav";

import { MorePanel } from "./MorePanel";

const ITEMS = [
  { id: "home", label: "Home", href: "/", icon: Gauge },
  { id: "review", label: "Review", href: "/review", icon: ListChecks },
  { id: "record", label: "Record", href: "/record", icon: PlusCircle },
  { id: "bills", label: "Bills", href: "/dues", icon: CalendarClock },
] as const;

const ITEM =
  "relative flex min-h-14 flex-1 flex-col items-center justify-center gap-0.5 text-xs font-medium text-fg-secondary aria-[current=page]:text-action-primary";

/** Phone navigation below 1024 px: four places and More, which leads to every other place (SC-001). */
export function BottomBar({ currentId, reviewCount }: { currentId?: PlaceId; reviewCount?: number | null }) {
  const [moreOpen, setMoreOpen] = useState(false);
  const inMore = currentId && !ITEMS.some((item) => item.id === currentId);
  return (
    <>
      <nav
        aria-label="Quick links"
        className="fixed inset-x-0 bottom-0 z-20 flex border-t border-line-subtle bg-surface lg:hidden print:hidden"
      >
        {ITEMS.map(({ id, label, href, icon: Icon }) => (
          <Link key={id} href={href} className={ITEM} aria-current={currentId === id ? "page" : undefined}>
            <Icon aria-hidden="true" className="size-5" />
            {label}
            {id === "review" && reviewCount ? <span className="sr-only"> ({reviewCount} to review)</span> : null}
            {id === "review" && reviewCount ? <span aria-hidden="true" className="absolute right-4 top-1 rounded-tag bg-action-primary px-1.5 text-xs text-fg-on-primary">{reviewCount}</span> : null}
          </Link>
        ))}
        <button type="button" className={ITEM} aria-current={inMore ? "page" : undefined} onClick={() => setMoreOpen(true)}>
          <MoreHorizontal aria-hidden="true" className="size-5" />
          More
        </button>
      </nav>
      <MorePanel open={moreOpen} onOpenChange={setMoreOpen} currentId={currentId} />
    </>
  );
}
