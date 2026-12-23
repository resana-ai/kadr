"use client";

import { askCopilot } from "@resana/ui/ai";
import { cn } from "@resana/ui/cn";
import { useQuery } from "@tanstack/react-query";
import { BriefcaseBusiness, CornerDownLeft, Search, Sparkles, User, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useMemo, useRef, useState } from "react";
import { usePathname, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { menuLinks } from "@/lib/copilot-launcher";
import { suggestionsFor } from "@/lib/copilot";
import type { Me } from "@/lib/types";
import { NAV } from "./shell/nav";

interface Hit {
  id: string;
  label: string;
  hint?: string;
  href: string;
  kind: "nav" | "job" | "candidate" | "copilot";
}

export function CommandPalette({
  open,
  onOpenChange,
  copilotUrl = null,
  reviewUrl = null,
  capabilities,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  copilotUrl?: string | null;
  reviewUrl?: string | null;
  capabilities: Me["capabilities"];
}) {
  const t = useTranslations("palette");
  const nav = useTranslations("nav");
  const lang = useLocale() === "fa" ? "fa" : "en";
  const router = useRouter();
  const pathname = usePathname();
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const input = useRef<HTMLInputElement>(null);
  const dialog = useRef<HTMLDialogElement>(null);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "k") {
        event.preventDefault();
        onOpenChange(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onOpenChange]);

  useEffect(() => {
    const node = dialog.current;
    if (!node) return;
    if (open && !node.open) {
      node.showModal();
      setQuery("");
      setActive(0);
      requestAnimationFrame(() => input.current?.focus());
    }
    if (!open && node.open) node.close();
  }, [open]);

  const term = query.trim();
  const { data: jobs } = useQuery({
    queryKey: ["palette-jobs", term],
    queryFn: () =>
      api<{ items: { id: string; title: string; status: string }[] }>(
        `/v1/jobs?status=all&limit=5&q=${encodeURIComponent(term)}`,
      ),
    enabled: open && term.length >= 2,
  });
  const canSearchPeople = (capabilities["candidate.resume.view"] ?? "none") !== "none";
  const { data: people } = useQuery({
    queryKey: ["palette-candidates", term],
    queryFn: () =>
      api<{ items: { id: string; name: string; headline?: string | null }[] }>(
        `/v1/candidates?limit=5&q=${encodeURIComponent(term)}`,
      ),
    enabled: open && canSearchPeople && term.length >= 2,
    retry: false,
  });

  const hits = useMemo<Hit[]>(() => {
    const navHits = NAV.filter((n) =>
      (!n.capability || (capabilities[n.capability] ?? "none") !== "none") &&
      (!term || nav(n.key).toLocaleLowerCase(lang).includes(term.toLocaleLowerCase(lang)))
    ).map<Hit>((n) => ({
      id: `nav-${n.key}`,
      label: nav(n.key),
      href: n.href,
      kind: "nav",
    }));
    const jobHits = (jobs?.items ?? []).map<Hit>((j) => ({
      id: j.id,
      label: j.title,
      href: `/jobs/${j.id}`,
      kind: "job",
    }));
    const personHits = (canSearchPeople ? people?.items ?? [] : []).map<Hit>((c) => ({
      id: c.id,
      label: c.name,
      hint: c.headline ?? undefined,
      href: `/candidates/${c.id}`,
      kind: "candidate",
    }));
    const found = [...jobHits, ...personHits, ...navHits];
    if (reviewUrl) {
      const reviews = menuLinks(reviewUrl, lang)
        .filter((r) => r.label.toLocaleLowerCase(lang).includes(term.toLocaleLowerCase(lang)))
        .map<Hit>((r) => ({ id: r.playbook, label: r.label, href: r.href, kind: "copilot" }));
      return (term ? [...found, ...reviews] : [...reviews, ...found]).slice(0, 12);
    }
    if (!copilotUrl) return found.slice(0, 12);
    if (term.length >= 2) {
      const ask: Hit = {
        id: "copilot-typed",
        label: term,
        href: copilotUrl,
        kind: "copilot",
      };
      return [...found.slice(0, 11), ask];
    }
    const asks = suggestionsFor(pathname, lang).map<Hit>((goal, index) => ({
      id: `copilot-${index}`,
      label: goal,
      href: copilotUrl,
      kind: "copilot",
    }));
    return [...asks, ...found].slice(0, 12);
  }, [jobs, people, nav, term, copilotUrl, reviewUrl, lang, pathname, capabilities, canSearchPeople]);

  useEffect(() => {
    if (open) document.getElementById(`hit-${hits[active]?.id}`)?.scrollIntoView?.({ block: "nearest" });
  }, [open, hits, active]);

  function go(hit: Hit | undefined) {
    if (!hit) return;
    onOpenChange(false);
    if (hit.kind === "copilot" && reviewUrl) window.open(hit.href, "_blank", "noopener,noreferrer");
    else if (hit.kind === "copilot") askCopilot(hit.label);
    else router.push(hit.href);
  }

  return (
    <dialog
      ref={dialog}
      aria-label={t("label")}
      onKeyDown={(event) => {
        if (event.key !== "Tab") return;
        event.preventDefault();
        if (event.target === input.current) event.currentTarget.querySelector("button")?.focus();
        else input.current?.focus();
      }}
      onCancel={(event) => {
        event.preventDefault();
        onOpenChange(false);
      }}
      onClick={(event) => {
        if (event.target === dialog.current) onOpenChange(false);
      }}
      className="m-auto mt-[12vh] w-[calc(100%-2rem)] max-w-xl bg-transparent p-0 text-fg backdrop:bg-ink-950/45 backdrop:backdrop-blur-[2px]"
    >
      {open ? (
        <div className="animate-pop overflow-hidden rounded-card border border-line bg-surface shadow-2xl">
          <div className="flex items-center gap-3 border-b border-line px-4">
            <Search className="size-5 text-muted" strokeWidth={1.75} aria-hidden />
            <input
              ref={input}
              value={query}
              onChange={(e) => {
                setQuery(e.target.value);
                setActive(0);
              }}
              onKeyDown={(e) => {
                if (e.nativeEvent.isComposing) return;
                if (e.key === "ArrowDown" && hits.length) {
                  e.preventDefault();
                  setActive((a) => (a + 1) % hits.length);
                } else if (e.key === "ArrowUp" && hits.length) {
                  e.preventDefault();
                  setActive((a) => (a - 1 + hits.length) % hits.length);
                } else if (e.key === "Enter") {
                  e.preventDefault();
                  go(hits[active]);
                }
              }}
              role="combobox"
              aria-label={t("label")}
              aria-expanded
              aria-controls="palette-list"
              aria-activedescendant={hits[active] ? `hit-${hits[active].id}` : undefined}
              placeholder={
                reviewUrl
                  ? lang === "fa"
                    ? "جست‌وجوی گزارش، صفحه یا کاندید…"
                    : "Find a review, a page or a candidate…"
                  : t(copilotUrl ? "placeholderAsk" : "placeholder")
              }
              className="h-14 min-w-0 flex-1 bg-transparent text-base outline-none placeholder:text-muted"
            />
            <button
              type="button"
              aria-label={lang === "fa" ? "بستن جست‌وجو" : "Close search"}
              onClick={() => onOpenChange(false)}
              className="grid size-11 shrink-0 place-items-center rounded-xl text-muted hover:bg-surface-2 hover:text-fg focus-visible:outline-2"
            >
              <X size={18} aria-hidden />
            </button>
          </div>
          <ul id="palette-list" role="listbox" className="max-h-[min(24rem,65dvh)] overflow-y-auto p-2">
            {hits.length === 0 ? (
              <li className="px-3 py-8 text-center text-sm text-muted">{t("empty")}</li>
            ) : (
              hits.map((hit, index) => {
                const Icon =
                  hit.kind === "copilot"
                    ? Sparkles
                    : hit.kind === "job"
                      ? BriefcaseBusiness
                      : hit.kind === "candidate"
                        ? User
                        : (NAV.find((n) => `nav-${n.key}` === hit.id)?.icon ?? Search);
                return (
                  <li
                    key={hit.id}
                    id={`hit-${hit.id}`}
                    role="option"
                    aria-selected={index === active}
                    onMouseEnter={() => setActive(index)}
                    onClick={() => go(hit)}
                    className={cn(
                      "flex min-h-11 cursor-pointer items-center gap-3 rounded-xl px-3 py-2.5 text-sm",
                      index === active ? "bg-accent/10" : "",
                    )}
                  >
                    <Icon
                      className={cn(
                        "size-4",
                        hit.kind === "copilot"
                          ? "text-violet-700 dark:text-[#c4b5fd]"
                          : "text-muted",
                      )}
                      strokeWidth={1.75}
                      aria-hidden
                    />
                    <span className="min-w-0 flex-1 truncate" dir="auto">
                      {hit.label}
                      {hit.hint ? (
                        <span className="ms-2 text-xs text-muted">{hit.hint}</span>
                      ) : null}
                    </span>
                    <span className="text-xs text-muted">{t(hit.kind)}</span>
                    {index === active ? (
                      <CornerDownLeft className="size-3.5 text-muted" aria-hidden />
                    ) : null}
                  </li>
                );
              })
            )}
          </ul>
        </div>
      ) : null}
    </dialog>
  );
}
