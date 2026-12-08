"use client";

import { X } from "lucide-react";
import { Dialog as RadixDialog, Popover as RadixPopover, Tooltip as RadixTooltip } from "radix-ui";
import { type ReactNode, useRef } from "react";

import { cn } from "@/lib/cn";

import { IconButton } from "./Button";

export interface SheetProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  children: ReactNode;
  footer?: ReactNode;
}

/** Shared modal chrome: scrim, title, close button, focus trap, Esc to close, focus returns to the opener. */
function Sheet({ open, onOpenChange, title, description, children, footer, panel }: SheetProps & { panel: string }) {
  // The dialog is controlled, so there is no Radix trigger to return focus to: remember the opener.
  const opener = useRef<HTMLElement | null>(null);
  return (
    <RadixDialog.Root open={open} onOpenChange={onOpenChange}>
      <RadixDialog.Portal>
        <RadixDialog.Overlay className="fixed inset-0 z-40 bg-scrim" />
        <RadixDialog.Content
          onOpenAutoFocus={() => {
            opener.current = document.activeElement as HTMLElement;
          }}
          onCloseAutoFocus={(event) => {
            event.preventDefault();
            opener.current?.focus();
          }}
          className={cn("fixed z-50 flex flex-col gap-4 bg-surface-raised p-6 text-fg-primary", panel)}
        >
          <div className="flex items-start justify-between gap-4">
            <RadixDialog.Title className="font-serif text-xl font-semibold">{title}</RadixDialog.Title>
            <RadixDialog.Close asChild>
              <IconButton label="Close" icon={<X className="size-5" />} />
            </RadixDialog.Close>
          </div>
          {description ? (
            <RadixDialog.Description className="text-sm text-fg-secondary">{description}</RadixDialog.Description>
          ) : (
            <RadixDialog.Description className="sr-only">{title}</RadixDialog.Description>
          )}
          <div className="min-h-0 flex-1 overflow-auto">{children}</div>
          {footer ? <div className="flex justify-end gap-2">{footer}</div> : null}
        </RadixDialog.Content>
      </RadixDialog.Portal>
    </RadixDialog.Root>
  );
}

/** Centred dialog for one focused decision. Never opened on page load; never stacked. */
export function Dialog(props: SheetProps) {
  return (
    <Sheet
      {...props}
      panel="left-1/2 top-1/2 max-h-[85vh] w-[calc(100%-2rem)] max-w-xl -translate-x-1/2 -translate-y-1/2 rounded-dialog shadow-dialog"
    />
  );
}

/** Side drawer for longer detail or forms; full width on a phone. */
export function Drawer(props: SheetProps) {
  return <Sheet {...props} panel="inset-y-0 right-0 w-full max-w-md shadow-dialog sm:rounded-l-dialog" />;
}

/** Click-to-open panel for secondary detail, such as a fact's status history. */
export function Popover({ trigger, children, label }: { trigger: ReactNode; children: ReactNode; label: string }) {
  return (
    <RadixPopover.Root>
      <RadixPopover.Trigger asChild>{trigger}</RadixPopover.Trigger>
      <RadixPopover.Portal>
        <RadixPopover.Content
          aria-label={label}
          sideOffset={6}
          className="z-50 w-72 rounded-card border border-line-subtle bg-surface-raised p-3 text-sm text-fg-primary shadow-popover"
        >
          {children}
        </RadixPopover.Content>
      </RadixPopover.Portal>
    </RadixPopover.Root>
  );
}

/** Tooltip for a short name or exact value. Opens on hover and keyboard focus; never the only copy of important text. */
export function Tooltip({ content, children }: { content: ReactNode; children: ReactNode }) {
  return (
    <RadixTooltip.Provider delayDuration={300}>
      <RadixTooltip.Root>
        <RadixTooltip.Trigger asChild>{children}</RadixTooltip.Trigger>
        <RadixTooltip.Portal>
          <RadixTooltip.Content
            sideOffset={4}
            className="z-50 max-w-xs rounded-tag bg-inverse px-2 py-1 text-xs text-fg-inverse"
          >
            {content}
          </RadixTooltip.Content>
        </RadixTooltip.Portal>
      </RadixTooltip.Root>
    </RadixTooltip.Provider>
  );
}
