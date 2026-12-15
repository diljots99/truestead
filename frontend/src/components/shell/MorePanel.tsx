"use client";

import Link from "next/link";

import { Drawer } from "@/components/ui/Overlays";
import { PLACES, type PlaceId } from "@/lib/nav";

import { NewDesignSwitch } from "./NewDesignSwitch";

/** Every place, for phones (and anyone who wants the full list), plus the way back to the old design. */
export function MorePanel({
  open,
  onOpenChange,
  currentId,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  currentId?: PlaceId;
}) {
  return (
    <Drawer open={open} onOpenChange={onOpenChange} title="All places">
      <nav aria-label="All places">
        <ul className="space-y-1">
          {PLACES.map(({ id, label, href, icon: Icon }) => (
            <li key={id}>
              <Link
                href={href}
                onClick={() => onOpenChange(false)}
                aria-current={currentId === id ? "page" : undefined}
                className="flex min-h-11 items-center gap-3 rounded-control px-2 text-sm font-medium text-fg-secondary hover:bg-hover aria-[current=page]:bg-hover aria-[current=page]:text-fg-primary"
              >
                <Icon aria-hidden="true" className="size-5" />
                {label}
              </Link>
            </li>
          ))}
          <li>
            <Link
              href="/all-screens"
              onClick={() => onOpenChange(false)}
              className="flex min-h-11 items-center gap-3 rounded-control px-2 text-sm font-medium text-fg-secondary hover:bg-hover"
            >
              All screens
            </Link>
          </li>
        </ul>
      </nav>
      <div className="mt-6 border-t border-line-subtle pt-4">
        <NewDesignSwitch compact />
      </div>
    </Drawer>
  );
}
