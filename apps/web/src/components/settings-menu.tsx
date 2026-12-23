"use client";

import { ChevronDown } from "lucide-react";
import type { ReactNode } from "react";

type Props = {
  label: string;
  current: string;
  icon?: ReactNode;
  children: ReactNode;
};

export function SettingsMenu({ label, current, icon, children }: Props) {
  return (
    <nav aria-label={label} className="min-w-0">
      <details
        key={current}
        className="group rounded-xl border border-line lg:hidden"
        onKeyDown={(event) => {
          const panel = event.currentTarget;
          if (!panel.open || event.key !== "Escape") return;
          event.preventDefault();
          event.stopPropagation();
          panel.open = false;
          panel.querySelector("summary")?.focus();
        }}
        onBlur={(event) => {
          if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) {
            event.currentTarget.open = false;
          }
        }}
        onClick={(event) => {
          if (event.target instanceof Element && event.target.closest("a")) {
            event.currentTarget.open = false;
          }
        }}
      >
        <summary
          data-settings-toggle=""
          className="flex min-h-11 cursor-pointer list-none items-center gap-2.5 rounded-xl px-3 py-2 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 [&::-webkit-details-marker]:hidden"
        >
          {icon}
          <span className="min-w-0 flex-1 break-words">{current}</span>
          <ChevronDown className="size-4 shrink-0 group-open:rotate-180" aria-hidden />
        </summary>
        <div className="flex min-w-0 flex-col gap-1 p-1">{children}</div>
      </details>
      <div className="hidden min-w-0 flex-col gap-1 lg:flex">{children}</div>
    </nav>
  );
}
