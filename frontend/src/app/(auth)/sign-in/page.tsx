import { BookOpen } from "lucide-react";
import type { Metadata } from "next";
import { Suspense } from "react";

import { SignInForm } from "@/components/auth/SignInForm";
import { ThemeToggle } from "@/components/layout/ThemeToggle";
import { Skeleton } from "@/components/ui/Skeleton";
import { safeNext } from "@/lib/auth";

export const metadata: Metadata = { title: "Sign in" };

async function Form({ searchParams }: { searchParams: Promise<{ next?: string }> }) {
  const { next } = await searchParams; // request-time data, so it is read inside <Suspense>
  return <SignInForm next={safeNext(next)} />;
}

/** Sign-in screen. Passwords and authenticator codes are handled by Django (research R10). */
export default function SignInPage({ searchParams }: { searchParams: Promise<{ next?: string }> }) {
  return (
    <div className="min-h-screen bg-canvas text-fg-primary">
      <header className="flex min-h-topbar items-center px-4 lg:px-8">
        <span className="flex items-center gap-2 font-serif text-xl font-semibold">
          <BookOpen aria-hidden="true" className="size-5 text-action-primary" />
          Truestead
        </span>
        <span className="flex-1" />
        <ThemeToggle />
      </header>
      <main id="content" className="mx-auto flex w-full max-w-reading flex-col px-4 py-12">
        <div className="space-y-2 pb-6">
          <h1 className="font-serif text-3xl font-semibold">Sign in</h1>
          <p className="text-fg-secondary">One true book for your household&apos;s money.</p>
        </div>
        <div className="rounded-card border border-line-subtle bg-surface p-6">
          <Suspense fallback={<Skeleton label="Loading the sign-in form" rows={3} />}>
            <Form searchParams={searchParams} />
          </Suspense>
        </div>
        <p className="pt-4 text-sm text-fg-muted">
          If you have turned on two-step sign-in, you will be asked for your authenticator code next.
        </p>
      </main>
    </div>
  );
}
