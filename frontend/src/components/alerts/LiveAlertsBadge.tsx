"use client";

import { useEffect, useState } from "react";

import { f05 } from "@/lib/f05";
import { AlertsBadge } from "./AlertsBadge";

/** The topbar bell with live counts: budget alerts not yet seen plus open unusual-spending alerts (Q7). */
export function LiveAlertsBadge() {
  const [counts, setCounts] = useState({ budget: 0, spending: 0 });

  useEffect(() => {
    let live = true;
    void Promise.all([
      f05<{ results: { seen: boolean }[] }>("GET", "/budget-alerts"),
      f05<{ results: unknown[] }>("GET", "/spending-alerts"),
    ]).then(([budget, spending]) => {
      if (!live) return;
      setCounts({
        budget: budget.ok ? budget.data.results.filter((a) => !a.seen).length : 0,
        spending: spending.ok ? spending.data.results.length : 0,
      });
    });
    return () => {
      live = false;
    };
  }, []);

  return <AlertsBadge budgetAlerts={counts.budget} spendingAlerts={counts.spending} />;
}
