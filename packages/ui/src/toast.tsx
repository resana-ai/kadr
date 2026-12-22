"use client";

import { CheckCircle2, Info, TriangleAlert, X } from "lucide-react";
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { cn } from "./cn";

export type ToastTone = "success" | "info" | "error";

export interface ToastInput {
  title: ReactNode;
  description?: ReactNode;
  tone?: ToastTone;
  duration?: number;
  action?: { label: ReactNode; onAction: () => void | Promise<void> };
  countdown?: boolean;
}

interface ToastItem extends ToastInput {
  id: number;
  created: number;
}

const ToastContext = createContext<{ push: (toast: ToastInput) => number; dismiss: (id: number) => void } | null>(
  null,
);

export function useToast() {
  const value = useContext(ToastContext);
  if (!value) throw new Error("useToast must be used inside <ToastProvider>");
  return value;
}

let counter = 0;

export function ToastProvider({ children, closeLabel = "Close" }: { children: ReactNode; closeLabel?: string }) {
  const [items, setItems] = useState<ToastItem[]>([]);
  const dismiss = useCallback((id: number) => setItems((all) => all.filter((t) => t.id !== id)), []);
  const push = useCallback((toast: ToastInput) => {
    counter += 1;
    const id = counter;
    setItems((all) => [...all.slice(-3), { ...toast, id, created: Date.now() }]);
    return id;
  }, []);
  const value = useMemo(() => ({ push, dismiss }), [push, dismiss]);
  return (
    <ToastContext value={value}>
      {children}
      <div
        aria-live="polite"
        aria-relevant="additions"
        className="pointer-events-none fixed inset-x-0 bottom-4 z-[60] flex flex-col items-center gap-2 px-4 sm:bottom-6 sm:items-end sm:pe-6 rtl:sm:items-start rtl:sm:ps-6"
      >
        {items.map((item) => (
          <Toast key={item.id} item={item} onDismiss={() => dismiss(item.id)} closeLabel={closeLabel} />
        ))}
      </div>
    </ToastContext>
  );
}

function Toast({ item, onDismiss, closeLabel }: { item: ToastItem; onDismiss: () => void; closeLabel: string }) {
  const duration = item.duration ?? 5000;
  const [left, setLeft] = useState(duration);

  useEffect(() => {
    const started = item.created;
    const timer = setInterval(() => {
      const remaining = duration - (Date.now() - started);
      setLeft(remaining);
      if (remaining <= 0) onDismiss();
    }, 200);
    return () => clearInterval(timer);
  }, [duration, item.created, onDismiss]);

  const Icon = item.tone === "error" ? TriangleAlert : item.tone === "success" ? CheckCircle2 : Info;
  return (
    <div
      role={item.tone === "error" ? "alert" : "status"}
      className="pointer-events-auto relative w-full max-w-sm animate-pop overflow-hidden rounded-xl border border-line bg-surface shadow-[var(--shadow-glow)]"
    >
      <div className="flex items-start gap-3 p-4">
        <Icon
          className={cn(
            "mt-0.5 size-5 shrink-0",
            item.tone === "error" ? "text-red-copper" : item.tone === "success" ? "text-success" : "text-sky-700 dark:text-sky",
          )}
          strokeWidth={1.75}
          aria-hidden
        />
        <div className="min-w-0 flex-1">
          <p className="text-sm font-semibold">{item.title}</p>
          {item.description ? <p className="mt-0.5 text-sm text-muted">{item.description}</p> : null}
        </div>
        {item.action ? (
          <button
            type="button"
            onClick={async () => {
              await item.action?.onAction();
              onDismiss();
            }}
            className="shrink-0 rounded-lg px-2.5 py-1 text-sm font-semibold text-violet-700 hover:bg-violet/10 dark:text-violet"
          >
            {item.action.label}
            {item.countdown ? (
              <span className="ms-1 tabular-nums text-muted">
                ({new Intl.NumberFormat(document.documentElement.lang || "en").format(Math.max(Math.ceil(left / 1000), 0))})
              </span>
            ) : null}
          </button>
        ) : null}
        <button
          type="button"
          onClick={onDismiss}
          aria-label={closeLabel}
          className="grid size-7 shrink-0 place-items-center rounded-full text-muted hover:bg-fg/5"
        >
          <X className="size-4" strokeWidth={1.75} aria-hidden />
        </button>
      </div>
      {item.countdown ? (
        <div className="h-1 bg-fg/5">
          <div
            className="h-full bg-flow transition-[width] duration-200 ease-linear"
            style={{ width: `${Math.max(0, (left / duration) * 100)}%` }}
          />
        </div>
      ) : null}
    </div>
  );
}
