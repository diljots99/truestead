"use client";

import { useEffect, useState } from "react";

import { f05 } from "@/lib/f05";

/** How many lines wait in To review (specs/026 US3), or null until known or when it cannot be read. */
export function useReviewCount(): number | null {
  const [count, setCount] = useState<number | null>(null);
  useEffect(() => {
    let live = true;
    void f05<{ count: number }>("GET", "/triage/summary").then((result) => {
      if (live && result.ok) setCount(result.data.count);
    });
    return () => {
      live = false;
    };
  }, []);
  return count;
}
