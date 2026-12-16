"use client";

import { Lock, LockOpen } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, BUTTON_SECONDARY, FIELD } from "@/components/ui/field";
import { ProtoTable } from "@/components/ui/Page";
import { api, csrfToken, newIdempotencyKey } from "@/lib/api/client";
import type { components } from "@/lib/api/schema";
import { problemText } from "@/lib/categories";

type Period = components["schemas"]["Period"];

const MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];

export function monthName(month: string): string {
  const [year, number] = month.split("-");
  return `${MONTHS[Number(number) - 1] ?? month} ${year}`;
}

/** Optional month locking (F01 US9): off by default; unlocking asks you to confirm it's you. */
export function PeriodsManager({ enabled, periods, proto = false }: { enabled: boolean; periods: Period[]; proto?: boolean }) {
  const router = useRouter();
  const [problem, setProblem] = useState<string | null>(null);
  const [needsReauth, setNeedsReauth] = useState(false);
  const [unlocking, setUnlocking] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);

  function fail(error: unknown, fallback: string) {
    const body = error as { code?: string } | undefined;
    setNeedsReauth(body?.code === "reauthentication_required");
    setProblem(problemText(error, fallback));
  }

  async function toggle() {
    setBusy(true);
    setProblem(null);
    const { error } = await api.PUT("/settings/period-locking", {
      headers: { "X-CSRFToken": csrfToken() },
      body: { enabled: !enabled },
    });
    setBusy(false);
    if (error) return fail(error, "Couldn't change the setting. Try again.");
    router.refresh();
  }

  async function lock(month: string) {
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST("/periods/{month}/lock", {
      params: { path: { month }, header: { "Idempotency-Key": newIdempotencyKey() } },
      headers: { "X-CSRFToken": csrfToken() },
    });
    setBusy(false);
    if (error) return fail(error, "Couldn't lock the month. Try again.");
    router.refresh();
  }

  async function unlock(month: string) {
    if (!reason.trim()) {
      setProblem("Say why you are unlocking this month.");
      return;
    }
    setBusy(true);
    setProblem(null);
    const { error } = await api.POST("/periods/{month}/unlock", {
      params: { path: { month }, header: { "Idempotency-Key": newIdempotencyKey() } },
      headers: { "X-CSRFToken": csrfToken() },
      body: { reason },
    });
    setBusy(false);
    if (error) return fail(error, "Couldn't unlock the month. Try again.");
    setUnlocking(null);
    setReason("");
    router.refresh();
  }

  return (
    <div className="max-w-reading space-y-6">
      {problem ? (
        <Alert tone="danger" title={needsReauth ? "Please confirm it's you" : "Not done"} live>
          {problem}
          {needsReauth ? (
            <>
              {" "}
              {/* eslint-disable-next-line @next/next/no-html-link-for-pages -- served by Django (allauth), not a Next.js page */}
              <a className="underline" href="/api/auth/reauthenticate/?next=/settings/periods">
                Confirm it&apos;s you
              </a>
              , then try again.
            </>
          ) : null}
        </Alert>
      ) : null}
      <section aria-labelledby="locking-heading" className="space-y-2">
        <h2 id="locking-heading" className="text-lg font-semibold">
          Month locking is {enabled ? "on" : "off"}
        </h2>
        <p className="text-fg-secondary">
          {enabled
            ? "You can lock a month once it is final. Nothing can then be recorded in it; corrections are dated in the next open month."
            : "Off: you can still add late entries to any past month, and reports update. Turn it on if you want finished months to stay fixed."}{" "}
          Turning it off never unlocks a month that is already locked.
        </p>
        <button type="button" disabled={busy} onClick={() => void toggle()} className={BUTTON_SECONDARY}>
          {enabled ? "Turn month locking off" : "Turn month locking on"}
        </button>
      </section>
      <section aria-labelledby="months-heading" className="space-y-2">
        <h2 id="months-heading" className="text-lg font-semibold">
          Months
        </h2>
        {periods.length === 0 ? (
          <p className="text-fg-secondary">No months to show yet. Record something first.</p>
        ) : proto ? (
          <>
            <ProtoTable
              caption="Month locking"
              columns={[{ h: "Month" }, { h: "State" }, { h: "Action" }]}
              rows={periods.map((p) => {
                const month = p.month ?? "";
                const locked = p.state === "locked";
                return [
                  monthName(month),
                  locked ? "Locked" : "Open",
                  locked ? (
                    <button key="a" type="button" className={BUTTON_SECONDARY} onClick={() => setUnlocking(month)}>
                      Unlock<span className="sr-only"> {monthName(month)}</span>
                    </button>
                  ) : enabled ? (
                    <button key="a" type="button" disabled={busy} className={BUTTON_SECONDARY} onClick={() => void lock(month)}>
                      Lock<span className="sr-only"> {monthName(month)}</span>
                    </button>
                  ) : (
                    "Turn locking on to lock it"
                  ),
                ];
              })}
            />
            {unlocking ? (
              <div className="flex flex-wrap items-end gap-2">
                <div className="min-w-64 flex-1 space-y-1">
                  <label htmlFor="unlock-reason" className="block text-sm font-medium">
                    Why are you unlocking {monthName(unlocking)}?
                  </label>
                  <input id="unlock-reason" value={reason} onChange={(e) => setReason(e.target.value)} className={FIELD} />
                </div>
                <button type="button" disabled={busy} className={BUTTON_PRIMARY} onClick={() => void unlock(unlocking)}>
                  Unlock month
                </button>
                <button type="button" className={BUTTON_SECONDARY} onClick={() => setUnlocking(null)}>
                  Cancel
                </button>
              </div>
            ) : null}
          </>
        ) : (
          <ul className="divide-y divide-line-subtle">
            {periods.map((p) => {
              const month = p.month ?? "";
              const locked = p.state === "locked";
              return (
                <li key={month} className="space-y-2 py-3">
                  <div className="flex flex-wrap items-center gap-3">
                    <span className="font-medium">{monthName(month)}</span>
                    <span className="inline-flex items-center gap-1 rounded-badge border border-line-subtle px-2 text-xs">
                      {locked ? <Lock aria-hidden="true" className="size-3.5" /> : <LockOpen aria-hidden="true" className="size-3.5" />}
                      {locked ? "Locked" : "Open"}
                    </span>
                    {!locked && p.fully_reconciled ? (
                      <span className="text-sm text-fg-secondary">Every account is reconciled. Ready to lock?</span>
                    ) : null}
                    {locked ? (
                      <button type="button" className={`${BUTTON_SECONDARY} ml-auto`} onClick={() => setUnlocking(month)}>
                        Unlock
                      </button>
                    ) : enabled ? (
                      <button type="button" disabled={busy} className={`${BUTTON_SECONDARY} ml-auto`} onClick={() => void lock(month)}>
                        Lock {monthName(month)}
                      </button>
                    ) : null}
                  </div>
                  {unlocking === month ? (
                    <div className="flex flex-wrap items-end gap-2">
                      <div className="min-w-64 flex-1 space-y-1">
                        <label htmlFor={`reason-${month}`} className="block text-sm font-medium">
                          Why are you unlocking {monthName(month)}?
                        </label>
                        <input id={`reason-${month}`} value={reason} onChange={(e) => setReason(e.target.value)} className={FIELD} />
                      </div>
                      <button type="button" disabled={busy} className={BUTTON_PRIMARY} onClick={() => void unlock(month)}>
                        Unlock month
                      </button>
                      <button type="button" className={BUTTON_SECONDARY} onClick={() => setUnlocking(null)}>
                        Cancel
                      </button>
                    </div>
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
}
