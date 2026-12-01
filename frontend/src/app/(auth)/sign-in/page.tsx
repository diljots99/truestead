import type { Metadata } from "next";

export const metadata: Metadata = { title: "Sign in" };

/**
 * Sign-in and multi-factor steps are served by django-allauth on this same origin (rewritten to the
 * API), so passwords, passkeys and authenticator codes never pass through this app (research R10).
 */
export default function SignInPage() {
  return (
    <div className="mx-auto max-w-reading space-y-4 py-12">
      <h1 className="font-serif text-3xl font-semibold">Sign in to Truestead</h1>
      <p className="text-fg-secondary">Use your passkey, or your password and authenticator code.</p>
      <a
        href="/accounts/login/?next=/"
        className="inline-flex min-h-10 items-center rounded-control bg-action-primary px-4 text-sm font-medium text-fg-on-primary hover:bg-action-primary-hover"
      >
        Continue to sign in
      </a>
    </div>
  );
}
