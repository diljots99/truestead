"use client";

import Link from "next/link";

import { BUTTON_SECONDARY } from "@/components/ui/field";
import { useSend } from "@/lib/useSend";

/** The two things you can do with a suggested asset: add it, or dismiss it. */
export function SuggestionActions({ id }: { id: string }) {
  const { send, problem } = useSend();
  return (
    <span className="flex flex-wrap items-center gap-2">
      <Link
        href={`/assets/new?suggestion=${id}`}
        className="inline-flex min-h-9 items-center rounded-control border border-line-input px-3 text-sm font-medium hover:bg-surface-sunken"
      >
        Add as asset
      </Link>
      <button type="button" className={BUTTON_SECONDARY} onClick={() => void send("POST", `/asset-suggestions/${id}/dismiss`)}>
        Dismiss
      </button>
      {problem ? <span className="text-sm text-danger-fg">{problem}</span> : null}
    </span>
  );
}
