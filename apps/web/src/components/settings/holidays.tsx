"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonClass } from "@resana/ui/button";
import { Card, CardHeader } from "@resana/ui/card";
import { DatePicker } from "@resana/ui/date-picker";
import { formatDate, formatNumber } from "@resana/ui/jalali";
import { Input } from "@resana/ui/input";
import { SectionTitle } from "@resana/ui/section-title";
import { CalendarHeart, ChevronLeft, ChevronRight, Plus, Trash2 } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useMemo, useState } from "react";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { SaveBar } from "./save-bar";
import { useSave } from "./use-save";

export interface Holiday {
  date: string;
  jalali: string;
  title: string;
  title_en?: string | null;
  source: string;
}

export function HolidaysSettings({ year, items, canEdit }: { year: number; items: Holiday[]; canEdit: boolean }) {
  const t = useTranslations("settings.holidays");
  const locale = useLocale() as "fa" | "en";
  const router = useRouter();
  const { busy, run } = useSave();
  const national = items.filter((h) => h.source !== "org");
  const initial = useMemo(() => items.filter((h) => h.source === "org").map((h) => ({ date: h.date, title: h.title, title_en: h.title_en ?? null })), [items]);
  const label = (h: { title: string; title_en?: string | null }) => (locale === "en" ? h.title_en || h.title : h.title);
  const [own, setOwn] = useState(initial);
  const [date, setDate] = useState<string | null>(null);
  const [title, setTitle] = useState("");
  const dirty = JSON.stringify(own) !== JSON.stringify(initial);

  async function save() {
    const ok = await run(() => api("/v1/holidays", { method: "PUT", body: own }));
    if (ok) router.refresh();
  }

  return (
    <Card>
      <CardHeader
        title={t("title", { year })}
        description={t("description")}
        icon={<CalendarHeart className="size-5" strokeWidth={1.75} aria-hidden />}
        action={
          <span className="flex gap-1">
            <Link href={`/settings/holidays?year=${year - 1}`} className={buttonClass({ size: "sm", variant: "ghost" })} aria-label={t("previous")}>
              <ChevronRight className="size-4 ltr:rotate-180" aria-hidden />
            </Link>
            <Link href={`/settings/holidays?year=${year + 1}`} className={buttonClass({ size: "sm", variant: "ghost" })} aria-label={t("next")}>
              <ChevronLeft className="size-4 ltr:rotate-180" aria-hidden />
            </Link>
          </span>
        }
      />
      <div className="grid gap-6 p-5 lg:grid-cols-2">
        <section aria-labelledby="org-holidays" className="flex flex-col gap-3">
          <SectionTitle as="h3" id="org-holidays" className="text-sm font-bold">
            {t("company")}
          </SectionTitle>
          {own.length === 0 ? <p className="rounded-xl bg-surface-2 p-4 text-sm text-muted">{t("noCompany")}</p> : null}
          <ul className="flex flex-col gap-2">
            {own.map((h, i) => (
              <li key={`${h.date}-${i}`} className="flex items-center gap-3 rounded-xl border border-line px-4 py-2.5">
                <span className="w-28 shrink-0 text-sm font-semibold tabular-nums">{formatDate(h.date, locale)}</span>
                <span className="min-w-0 flex-1 truncate text-sm">{label(h)}</span>
                {canEdit ? (
                  <Button size="sm" variant="ghost" aria-label={t("remove", { title: h.title })} onClick={() => setOwn((all) => all.filter((_, j) => j !== i))} icon={<Trash2 className="size-4" aria-hidden />} />
                ) : null}
              </li>
            ))}
          </ul>
          {canEdit ? (
            <div className="flex flex-col gap-2 rounded-xl border border-dashed border-line p-3">
              <div className="grid gap-2 sm:grid-cols-[auto_1fr]">
                <DatePicker locale={locale} value={date} onChange={setDate} label={t("date")} />
                <Input aria-label={t("name")} placeholder={t("namePlaceholder")} value={title} onChange={(e) => setTitle(e.target.value)} />
              </div>
              <Button
                size="sm"
                variant="soft"
                className="self-start"
                disabled={!date || !title.trim()}
                onClick={() => {
                  if (!date) return;
                  setOwn((all) => [...all, { date, title: title.trim(), title_en: title.trim() }].sort((a, b) => a.date.localeCompare(b.date)));
                  setDate(null);
                  setTitle("");
                }}
                icon={<Plus className="size-4" aria-hidden />}
              >
                {t("add")}
              </Button>
            </div>
          ) : null}
          {canEdit ? <SaveBar busy={busy} disabled={!dirty} onSave={save} /> : null}
        </section>
        <section aria-labelledby="national-holidays" className="flex flex-col gap-3">
          <h3 id="national-holidays" className="flex items-center gap-2 text-sm font-bold">
            {t("national")}
            <Badge tone="neutral">{formatNumber(national.length, locale)}</Badge>
          </h3>
          <p className="text-xs text-muted">{t("nationalHint")}</p>
          <div role="region" aria-labelledby="national-holidays" tabIndex={0} className="max-h-[28rem] overflow-y-auto rounded-xl border border-line focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus">
            <ul className="divide-y divide-line">
              {national.map((h) => (
                <li key={h.date} className="flex items-center gap-3 px-4 py-2 text-sm">
                  <span className="w-28 shrink-0 tabular-nums text-muted">{formatDate(h.date, locale)}</span>
                  <span className="min-w-0 flex-1 truncate">{label(h)}</span>
                </li>
              ))}
            </ul>
          </div>
        </section>
      </div>
    </Card>
  );
}
