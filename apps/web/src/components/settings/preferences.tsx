"use client";

import { buttonClass } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Select, Textarea } from "@resana/ui/input";
import { SectionTitle } from "@resana/ui/section-title";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { api } from "@/lib/api/browser";
import { SaveBar } from "./save-bar";
import { useSave } from "./use-save";

interface Prefs {
  locale: string;
  calendar: string;
  default_view: string;
  signature: string;
}

export function PreferencesSettings({ initial, noticesUrl }: { initial: Prefs; noticesUrl: string }) {
  const t = useTranslations("settings.preferences");
  const s = useTranslations("settings");
  const [prefs, setPrefs] = useState(initial);
  const [dirty, setDirty] = useState(false);
  const { busy, run } = useSave();

  function set<K extends keyof Prefs>(key: K, value: Prefs[K]) {
    setPrefs((p) => ({ ...p, [key]: value }));
    setDirty(true);
  }

  async function save() {
    const next = await run(() =>
      api<Prefs>("/v1/me/settings", {
        method: "PATCH",
        body: { locale: prefs.locale, calendar: prefs.calendar, default_view: prefs.default_view, signature: prefs.signature },
      }),
    );
    if (next) setDirty(false);
  }

  return (
    <Card>
      <CardHeader title={s("sections.preferences")} />
      <CardBody className="flex flex-col gap-5">
        <div className="grid gap-4 sm:grid-cols-3">
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("locale")}
            <Select value={prefs.locale} onChange={(e) => set("locale", e.target.value)}>
              <option value="en">English</option>
              <option value="fa">فارسی</option>
            </Select>
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("calendar")}
            <Select value={prefs.calendar} onChange={(e) => set("calendar", e.target.value)}>
              {["gregorian", "jalali"].map((c) => (
                <option key={c} value={c}>
                  {t(`calendars.${c}`)}
                </option>
              ))}
            </Select>
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("view")}
            <Select value={prefs.default_view} onChange={(e) => set("default_view", e.target.value)}>
              {["kanban", "list"].map((v) => (
                <option key={v} value={v}>
                  {t(`views.${v}`)}
                </option>
              ))}
            </Select>
          </label>
        </div>
        <label className="flex flex-col gap-1.5 text-sm font-medium">
          {t("signature")}
          <Textarea value={prefs.signature ?? ""} rows={3} maxLength={500} onChange={(e) => set("signature", e.target.value)} />
        </label>
        <section className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line p-4">
          <div className="min-w-0">
            <SectionTitle as="h3" className="text-sm font-bold">{t("notifications")}</SectionTitle>
            <p className="mt-1 text-sm text-muted">{t("notificationsBody")}</p>
          </div>
          <a href={noticesUrl} target="_blank" rel="noreferrer" className={buttonClass({ variant: "outline", size: "sm" })}>
            {t("notificationsOpen")}
          </a>
        </section>
        <SaveBar busy={busy} disabled={!dirty} onSave={save} />
      </CardBody>
    </Card>
  );
}
