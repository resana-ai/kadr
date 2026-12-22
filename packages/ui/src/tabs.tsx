"use client";

import { type KeyboardEvent, type ReactNode, useId, useRef } from "react";
import { cn } from "./cn";

export interface TabItem {
  id: string;
  label: ReactNode;
  count?: number | undefined;
}

export function Tabs({
  items,
  value,
  onChange,
  className,
  label,
}: {
  items: TabItem[];
  value: string;
  onChange: (id: string) => void;
  className?: string;
  label: string;
}) {
  const base = useId();
  const refs = useRef<(HTMLButtonElement | null)[]>([]);

  function onKey(event: KeyboardEvent<HTMLButtonElement>, index: number) {
    const rtl = getComputedStyle(event.currentTarget).direction === "rtl";
    const next = { ArrowRight: rtl ? -1 : 1, ArrowLeft: rtl ? 1 : -1, Home: -index, End: items.length - 1 - index }[
      event.key
    ];
    if (next === undefined) return;
    event.preventDefault();
    const target = (index + next + items.length) % items.length;
    const item = items[target];
    if (!item) return;
    onChange(item.id);
    refs.current[target]?.focus();
  }

  return (
    <div
      role="tablist"
      aria-label={label}
      className={cn("flex items-center gap-1 overflow-x-auto border-b border-line", className)}
    >
      {items.map((item, index) => {
        const selected = item.id === value;
        return (
          <button
            key={item.id}
            ref={(node) => {
              refs.current[index] = node;
            }}
            id={`${base}-${item.id}`}
            role="tab"
            type="button"
            aria-selected={selected}
            tabIndex={selected ? 0 : -1}
            onKeyDown={(event) => onKey(event, index)}
            onClick={() => onChange(item.id)}
            className={cn(
              "relative -mb-px inline-flex h-11 items-center gap-2 whitespace-nowrap px-3 text-sm font-medium transition-colors",
              selected ? "text-fg" : "text-muted hover:text-fg",
            )}
          >
            {item.label}
            {item.count !== undefined ? (
              <span className="rounded-full bg-fg/5 px-1.5 text-xs tabular-nums text-muted">{item.count}</span>
            ) : null}
            <span
              aria-hidden
              className={cn(
                "absolute inset-x-2 bottom-0 h-0.5 rounded-full transition-opacity",
                selected ? "bg-flow opacity-100" : "opacity-0",
              )}
            />
          </button>
        );
      })}
    </div>
  );
}
