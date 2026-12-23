"use client";

import { askCopilot } from "@resana/ui/ai";
import { MessageSquareText } from "lucide-react";
import { copilotEndpoint } from "@/lib/copilot-launcher";

export function assistantWorkspace(base: string | null, org: string | null | undefined, lang: "en" | "fa") {
  const endpoint = copilotEndpoint(base ?? undefined);
  if (!endpoint || !org || !/^org_[A-Za-z0-9_-]{3,60}$/.test(org)) return null;
  const url = new URL(endpoint);
  url.search = new URLSearchParams({ org, lang, playbook: "kadr_roles", guidance: "actions" }).toString();
  return url.href;
}

export function WorkspaceAssistant({ lang, href }: { lang: "en" | "fa"; href: string | null }) {
  const label = lang === "fa" ? "باز کردن دستیار کادر" : "Open Kadr AI assistant";
  const className = "inline-flex h-11 min-w-11 shrink-0 items-center justify-center gap-2 rounded-xl border border-fg bg-fg px-2 text-sm font-semibold text-bg transition-opacity hover:opacity-85 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fg sm:px-3";
  const children = (
    <>
      <MessageSquareText aria-hidden className="size-5" strokeWidth={1.75} />
      <span className="hidden whitespace-nowrap sm:inline">{lang === "fa" ? "دستیار" : "Ask AI"}</span>
    </>
  );
  const open = (trigger: HTMLElement) => {
    trigger.focus({ preventScroll: true });
    askCopilot();
  };
  if (!href) {
    return (
      <button type="button" data-slot="header-assistant" data-inline="true" title={label} aria-label={label}
        className={className} onClick={(event) => open(event.currentTarget)}>
        {children}
      </button>
    );
  }
  return (
    <a
      data-slot="header-assistant" data-inline="true"
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      title={label}
      aria-label={label}
      className={className}
      onClick={(event) => {
        if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey ||
          event.shiftKey || event.altKey) return;
        event.preventDefault();
        open(event.currentTarget);
      }}
    >
      {children}
    </a>
  );
}
