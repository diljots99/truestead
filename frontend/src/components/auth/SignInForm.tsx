"use client";

import { useEffect, useRef, useState } from "react";

import { Alert } from "@/components/ui/Alert";
import { BUTTON_PRIMARY, FIELD } from "@/components/ui/field";
import { csrfToken } from "@/lib/api/client";

/**
 * Email and password sign-in. The form posts to Django's own sign-in on this same address
 * (/api/auth/login/, a rewrite), so Django checks the password, sets the session and asks for the
 * authenticator code when one is set up. Nothing is stored in the browser by this component.
 */
export function SignInForm({ next }: { next: string }) {
  const [problem, setProblem] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Visiting Django's sign-in page once gives the browser its CSRF cookie.
  // Submitting before it arrives would be refused (UX-010), so submit waits for it.
  const primed = useRef<Promise<unknown>>(Promise.resolve());
  useEffect(() => {
    primed.current = fetch("/api/auth/login/", { credentials: "same-origin" }).catch(() => undefined);
  }, []);

  async function submit(form: HTMLFormElement) {
    const data = new FormData(form);
    const login = String(data.get("login")).trim();
    const password = String(data.get("password"));
    if (!login || !password) {
      setProblem("Enter your email and password.");
      return;
    }
    setBusy(true);
    setProblem(null);
    try {
      await primed.current;
      const response = await fetch("/api/auth/login/", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/x-www-form-urlencoded", "X-CSRFToken": csrfToken() },
        body: new URLSearchParams({ login, password }),
      });
      const path = new URL(response.url).pathname;
      if (response.redirected && !path.startsWith("/api/auth/login")) {
        // Signed in. A further step (for example the authenticator code) is a Django page.
        window.location.assign(path.startsWith("/api/auth/") ? path : next);
        return;
      }
      if (response.status === 403) {
        // Not a wrong password: the security check cookie was missing (UX-010).
        setProblem("The page wasn't ready yet. Wait a moment, then try again.");
        setBusy(false);
        return;
      }
      const page = await response.text();
      setProblem(
        page.includes("Too many failed login attempts")
          ? "Too many tries. Wait a few minutes, then try again."
          : "That email and password don't match. Check them and try again.",
      );
    } catch {
      setProblem("Couldn't reach the server. Check your connection and try again.");
    }
    setBusy(false);
  }

  return (
    <form
      className="space-y-5"
      noValidate
      onSubmit={(event) => {
        event.preventDefault();
        void submit(event.currentTarget);
      }}
    >
      {problem ? (
        <Alert tone="danger" title="Not signed in" live>
          {problem}
        </Alert>
      ) : null}
      <div className="space-y-1">
        <label htmlFor="signin-email" className="block text-sm font-medium">
          Email
        </label>
        <input
          id="signin-email"
          name="login"
          type="email"
          autoComplete="username"
          inputMode="email"
          required
          className={FIELD}
        />
      </div>
      <div className="space-y-1">
        <label htmlFor="signin-password" className="block text-sm font-medium">
          Password
        </label>
        <input
          id="signin-password"
          name="password"
          type="password"
          autoComplete="current-password"
          required
          className={FIELD}
        />
      </div>
      <button type="submit" disabled={busy} aria-busy={busy || undefined} className={`${BUTTON_PRIMARY} w-full`}>
        {busy ? "Signing in…" : "Sign in"}
      </button>
    </form>
  );
}
