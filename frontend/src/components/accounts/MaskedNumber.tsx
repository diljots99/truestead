"use client";

import { Copy, Eye, EyeOff } from "lucide-react";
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
  hasFullNumber = true,
  canReveal = true,
  compact = false,
  seconds = 30,
}: {
  accountId: string;
  last4: string | null | undefined;
  /** Leave out where the screen doesn't know: asking then says if only four digits were saved. */
  hasFullNumber?: boolean;
  canReveal?: boolean;
  /** One line with an eye button, for lists, tables and headers. */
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

  function hide() {
    setPhase("masked");
    setNumber("");
  }

  const confirmLink = needsReauth ? (
    <>
      {" "}
      <a className="underline" href={`/api/auth/reauthenticate/?next=${encodeURIComponent(window.location.pathname)}`}>
        Confirm it&apos;s you
      </a>
      , then try again.
    </>
  ) : null;

  if (compact) {
    if (!canReveal) return masked;
    const shown = phase === "revealed";
    const Icon = shown ? EyeOff : Eye;
    return (
      // Above a card's stretched link, so the button is not swallowed by it.
      <span className="relative z-10 inline-flex flex-wrap items-center gap-1 align-middle">
        {shown ? <span className="font-mono">{number}</span> : masked}
        <button
          type="button"
          disabled={phase === "loading"}
          aria-busy={phase === "loading" || undefined}
          aria-label={shown ? `Hide number ending ${last4}` : `Show full number ending ${last4}`}
          onClick={() => (shown ? hide() : void reveal())}
          className="inline-flex size-8 items-center justify-center rounded-control text-fg-secondary hover:bg-surface-sunken"
        >
          <Icon aria-hidden="true" className="size-4" />
        </button>
        <span role="status" className="sr-only">
          {shown ? `Number shown for ${seconds} seconds.` : ""}
        </span>
        {problem ? (
          <span role="alert" className="text-sm text-danger-fg">
            {problem}
            {confirmLink}
          </span>
        ) : null}
      </span>
    );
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
          {confirmLink}
        </p>
      ) : null}
    </div>
  );
}
