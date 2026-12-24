"use client";

import { askCopilot, briefPage } from "@resana/ui/ai";
import { ChevronDown, Sparkles } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useRef, useState } from "react";

const CHIP =
  "flex min-h-11 min-w-0 items-center justify-center gap-1.5 rounded-lg border border-line px-2.5 py-1 text-xs leading-relaxed text-fg transition-colors hover:border-fg focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fg";

export function CopilotStrip({ prompts }: { prompts: string[] }) {
  const t = useTranslations("shell");
  const id = useId();
  const button = useRef<HTMLButtonElement>(null);
  const [expanded, setExpanded] = useState(false);
  return (
    <nav
      aria-label={t("copilotSuggests")}
      data-slot="assistant-prompts"
      className="grid shrink-0 grid-cols-2 gap-2 border-b border-line px-4 py-2 sm:px-6 lg:grid-cols-[max-content_minmax(0,1fr)] lg:px-8"
      onKeyDown={(event) => {
        if (event.key === "Escape" && expanded && button.current?.offsetWidth) {
          setExpanded(false);
          button.current.focus();
        }
      }}
    >
      <button type="button" onClick={briefPage} className={`${CHIP} bg-surface font-semibold`}>
        <Sparkles className="size-3.5 shrink-0" aria-hidden />
        {t("briefPage")}
      </button>
      <button
        type="button"
        data-slot="prompt-toggle"
        ref={button}
        aria-expanded={expanded}
        aria-controls={id}
        onClick={() => setExpanded((open) => !open)}
        className={`${CHIP} lg:hidden`}
      >
        {t("copilotSuggests")}
        <ChevronDown className={expanded ? "size-4 shrink-0 rotate-180" : "size-4 shrink-0"} aria-hidden />
      </button>
      <div
        id={id}
        data-expanded={expanded}
        className="col-span-full hidden grid-cols-1 gap-2 data-[expanded=true]:grid lg:col-auto lg:grid lg:grid-flow-col lg:auto-cols-fr"
      >
        {prompts.slice(0, 3).map((prompt) => (
          <button
            key={prompt}
            type="button"
            onClick={() => askCopilot(prompt)}
            className={`${CHIP} text-balance [overflow-wrap:anywhere]`}
          >
            {prompt}
          </button>
        ))}
      </div>
    </nav>
  );
}

