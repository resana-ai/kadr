"use client";

import { Button } from "@resana/ui/button";
import { cn } from "@resana/ui/cn";
import { Input } from "@resana/ui/input";
import { formatNumber } from "@resana/ui/jalali";
import { SectionTitle } from "@resana/ui/section-title";
import { Play, Scale } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useMemo, useState } from "react";
import { BandBadge } from "@/components/chips";
import { useRouter } from "@/i18n/navigation";
import type { Band } from "@/lib/types";

export interface Pick {
  id: string;
  display_name: string;
  band: Band | null;
  stage_id: string;
  headline: string | null;
}

export function ComparePicker({ jobId, picks, initial, max, compact = false }: { jobId: string; picks: Pick[]; initial: string[]; max: number; compact?: boolean }) {
  const t = useTranslations("compare");
  const locale = useLocale() as "fa" | "en";
  const router = useRouter();
  const [chosen, setChosen] = useState<string[]>(initial.filter((id) => picks.some((p) => p.id === id)));
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(!compact);
  const shown = useMemo(() => {
    const needle = query.trim().toLocaleLowerCase(locale);
    if (!needle) return picks;
    return picks.filter((p) => `${p.display_name} ${p.headline ?? ""}`.toLocaleLowerCase(locale).includes(needle));
  }, [picks, query, locale]);
  const toggle = (id: string) => {
    setChosen((current) => (current.includes(id) ? current.filter((x) => x !== id) : current.length >= max ? current : [...current, id]));
  };
  const go = () => {
    const href = `/jobs/${jobId}/compare?ids=${chosen.join(",")}`;
    router.push(href as Parameters<typeof router.push>[0]);
    if (compact) setOpen(false);
  };
  if (compact && !open) {
    return (
      <Button variant="outline" size="sm" onClick={() => setOpen(true)} icon={<Scale className="size-4" strokeWidth={1.75} aria-hidden />}>
        {t("change")}
      </Button>
    );
  }
  return (
    <section aria-label={t("pick")} className={cn("surface-card flex flex-col gap-4 p-5", compact ? "w-full" : "")}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <SectionTitle as="h3" className="font-semibold">{t("pick")}</SectionTitle>
          <p className="mt-0.5 text-sm text-muted">{t("pickHint", { max: formatNumber(max, locale) })}</p>
        </div>
        <div className="flex items-center gap-2">
          <span className="text-sm tabular-nums text-muted" aria-live="polite">
            {t("chosen", { count: formatNumber(chosen.length, locale), max: formatNumber(max, locale) })}
          </span>
          <Button variant="primary" size="sm" disabled={chosen.length < 2} onClick={go}><Play aria-hidden />
            {t("go")}
          </Button>
        </div>
      </div>
      {picks.length > 8 ? <Input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t("search")} aria-label={t("search")} /> : null}
      <ul className="grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
        {shown.map((p) => {
          const on = chosen.includes(p.id);
          const full = !on && chosen.length >= max;
          return (
            <li key={p.id}>
              <label
                className={cn(
                  "flex cursor-pointer items-start gap-3 rounded-xl border p-3 transition-colors",
                  on ? "border-accent bg-accent/5" : "border-line hover:border-line-strong",
                  full ? "cursor-not-allowed opacity-50" : "",
                )}
              >
                <input type="checkbox" className="mt-1 size-4 accent-[var(--color-accent)]" checked={on} disabled={full} onChange={() => toggle(p.id)} />
                <span className="min-w-0 flex-1">
                  <span className="flex items-center gap-2">
                    <span className="truncate font-medium">{p.display_name}</span>
                    <BandBadge band={p.band} />
                  </span>
                  {p.headline ? <span className="mt-0.5 block truncate text-xs text-muted">{p.headline}</span> : null}
                </span>
              </label>
            </li>
          );
        })}
      </ul>
      {shown.length === 0 ? <p className="text-sm text-muted">{t("noMatch")}</p> : null}
    </section>
  );
}
