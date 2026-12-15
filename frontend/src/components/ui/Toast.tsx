"use client";

import { X } from "lucide-react";
import { createContext, type ReactNode, useCallback, useContext, useMemo, useState } from "react";

import { Button, IconButton } from "./Button";

interface ToastItem {
  id: number;
  message: string;
  undo?: () => void | Promise<void>;
}

interface ToastApi {
  /** Confirms an action that already happened. Never the only copy of important information. */
  toast: (message: string, options?: { undo?: () => void | Promise<void> }) => void;
}

const ToastContext = createContext<ToastApi | null>(null);

/** Hook for showing a toast. Throws a clear error outside a ToastProvider. */
export function useToast(): ToastApi {
  const api = useContext(ToastContext);
  if (!api) throw new Error("useToast must be used inside a ToastProvider");
  return api;
}

/** Like `useToast`, but null outside a provider, for components that also run in the old frame. */
export function useOptionalToast(): ToastApi | null {
  return useContext(ToastContext);
}

let nextId = 1;

/** Polite live region of dismissible confirmations. Toasts stay until dismissed, so they can be read. */
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const toast = useCallback((message: string, options?: { undo?: () => void | Promise<void> }) => {
    setItems((current) => [...current, { id: nextId++, message, undo: options?.undo }]);
  }, []);
  const api = useMemo(() => ({ toast }), [toast]);
  return (
    <ToastContext.Provider value={api}>
      {children}
      <div role="status" aria-live="polite" className="fixed bottom-4 right-4 z-50 grid gap-2">
        {items.map((item) => (
          <div
            key={item.id}
            className="flex items-center gap-2 rounded-card border border-line-subtle bg-surface-raised p-3 text-sm text-fg-primary shadow-popover"
          >
            <span>{item.message}</span>
            {item.undo ? (
              <Button
                variant="secondary"
                size="compact"
                onClick={() => {
                  void item.undo?.();
                  setItems((current) => current.filter((i) => i.id !== item.id));
                }}
              >
                Undo
              </Button>
            ) : null}
            <IconButton
              label="Dismiss"
              icon={<X className="size-4" />}
              onClick={() => setItems((current) => current.filter((i) => i.id !== item.id))}
            />
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}
