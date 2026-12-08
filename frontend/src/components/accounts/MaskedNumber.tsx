"use client";

import { Copy, Eye } from "lucide-react";
import { useEffect, useState } from "react";

import { BUTTON_SECONDARY } from "@/components/ui/field";
import { api, csrfToken } from "@/lib/api/client";
import { problemText } from "@/lib/categories";

type Phase = "masked" | "loading" | "revealed";

/**
 * An account number shown as ••1234. The full number appears only after the server agrees (the
 * person must have confirmed it is them recently), stays for `seconds`, and is then hidden again.
 * It is held in memory only, never in storage or the address bar (design-system "MaskedNumber").
 */
export function MaskedNumber({
  accountId,
  last4,
  hasFullNumber,
  canReveal,
  compact = false,
  seconds = 30,
}: {
  accountId: string;
  last4: string | null | undefined;
  hasFullNumber: boolean;
  canReveal: boolean;
  /** Show only the masked text, with no reveal control (for lists). */
  compact?: boolean;
  seconds?: number;
}) {
  const [phase, setPhase] = useState<Phase>("masked");
  const [number, setNumber] = useState("");
  const [left, setLeft] = useState(0);
  const [problem, setProblem] = useState<string | null>(null);
  const [needsReauth, setNeedsReauth] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (phase !== "revealed") return;
    const timer = setTimeout(() => {
      if (left <= 1) {
        setPhase("masked");
        setNumber("");
      } else {
        setLeft((n) => n - 1);
      }
    }, 1000);
    return () => clearTimeout(timer);
  }, [phase, left]);

  if (!last4) {
    return <span className="text-fg-muted">No number recorded</span>;
  }
  const masked = <span className="font-mono">••{last4}</span>;
  if (compact) return masked;

  async function reveal() {
    setPhase("loading");
    setProblem(null);
    setNeedsReauth(false);
    const { data, error } = await api.POST("/financial-accounts/{accountId}/reveal-number", {
      params: { path: { accountId } },
      headers: { "X-CSRFToken": csrfToken() },
    });
    if (error || !data) {
      setNeedsReauth((error as { code?: string } | undefined)?.code === "reauthentication_required");
      setProblem(problemText(error, "Couldn't show the number. Try again in a moment."));
      setPhase("masked");
      return;
    }
    setNumber(data.account_number);
    setLeft(seconds);
    setCopied(false);
    setPhase("revealed");
  }

  async function copy() {
    await navigator.clipboard.writeText(number);
    setCopied(true);
  }

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap items-center gap-3">
        {phase === "revealed" ? <span className="font-mono">{number}</span> : masked}
        {!hasFullNumber ? (
          <span className="text-sm text-fg-muted">Last 4 digits only</span>
        ) : !canReveal ? (
          <span className="text-sm text-fg-muted">Only the owner or a legal holder can see the full number.</span>
        ) : phase === "revealed" ? (
          <>
            <span className="text-sm text-fg-secondary">Hides in {left} seconds</span>
            <button type="button" onClick={() => void copy()} className={`${BUTTON_SECONDARY} inline-flex items-center gap-2`}>
              <Copy aria-hidden="true" className="size-4" />
              Copy
            </button>
          </>
        ) : (
          <button
            type="button"
            disabled={phase === "loading"}
            aria-busy={phase === "loading" || undefined}
            onClick={() => void reveal()}
            className={`${BUTTON_SECONDARY} inline-flex items-center gap-2`}
          >
            <Eye aria-hidden="true" className="size-4" />
            {phase === "loading" ? "Checking…" : "Show full number"}
          </button>
        )}
      </div>
      <div role="status" className="text-sm">
        {phase === "revealed" ? <span className="sr-only">Number shown for {seconds} seconds.</span> : null}
        {copied ? <span className="text-fg-secondary">Copied.</span> : null}
      </div>
      {problem ? (
        <p role="alert" className="text-sm text-danger-fg">
          {problem}
          {needsReauth ? (
            <>
              {" "}
              <a className="underline" href={`/api/auth/reauthenticate/?next=${encodeURIComponent(window.location.pathname)}`}>
                Confirm it&apos;s you
              </a>
              , then try again.
            </>
          ) : null}
        </p>
      ) : null}
    </div>
  );
}
