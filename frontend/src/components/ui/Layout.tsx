import { ChevronRight } from "lucide-react";
import Link from "next/link";
import type { FormEvent, ReactNode } from "react";

export interface Crumb {
  label: string;
  href?: string;
}

/** Where you are. The last crumb is the current page (aria-current), earlier ones are links. */
export function Breadcrumbs({ items }: { items: Crumb[] }) {
  return (
    <nav aria-label="Breadcrumb">
      <ol className="flex flex-wrap items-center gap-1 text-sm text-fg-secondary">
        {items.map((item, index) => {
          const last = index === items.length - 1;
          return (
            <li key={`${item.label}-${index}`} className="flex items-center gap-1">
              {item.href && !last ? (
                <Link href={item.href} className="text-fg-link underline hover:text-fg-link-hover">
                  {item.label}
                </Link>
              ) : (
                <span aria-current={last ? "page" : undefined}>{item.label}</span>
              )}
              {last ? null : <ChevronRight aria-hidden="true" className="size-4" />}
            </li>
          );
        })}
      </ol>
    </nav>
  );
}

export interface FormError {
  /** The id of the field with the problem, so the summary can link to it. */
  fieldId: string;
  message: string;
}

/**
 * Form with an error summary on top after a failed submit: each message links to its field. The
 * summary takes focus so a screen reader announces it (WCAG 3.3.1).
 */
export function FormLayout({
  title,
  errors = [],
  onSubmit,
  children,
  actions,
}: {
  title: string;
  errors?: FormError[];
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  children: ReactNode;
  actions: ReactNode;
}) {
  return (
    <form onSubmit={onSubmit} noValidate aria-label={title} className="grid max-w-reading gap-4">
      {errors.length > 0 ? (
        <div
          role="alert"
          tabIndex={-1}
          ref={(node) => node?.focus()}
          className="rounded-card border border-danger-border bg-danger-bg p-4 text-danger-fg"
        >
          <h2 className="font-medium">
            {errors.length === 1 ? "There is 1 problem to fix" : `There are ${errors.length} problems to fix`}
          </h2>
          <ul className="mt-2 list-disc pl-5">
            {errors.map((error) => (
              <li key={error.fieldId}>
                <a href={`#${error.fieldId}`} className="underline">
                  {error.message}
                </a>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {children}
      <div className="flex gap-2">{actions}</div>
    </form>
  );
}
