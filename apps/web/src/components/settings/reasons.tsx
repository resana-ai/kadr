"use client";

import { Button } from "@resana/ui/button";
import { Card, CardHeader } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Input, Switch } from "@resana/ui/input";
import { ArrowDown, ArrowUp, ListX, Plus } from "lucide-react";
import { useTranslations } from "next-intl";
import { useMemo, useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { SaveBar } from "./save-bar";
import { useSave } from "./use-save";

export interface Reason {
  code: string;
  label_fa: string;
  label_en: string;
  candidate_facing: boolean;
  active: boolean;
}

function codeFor(label: string, taken: Set<string>): string {
  const base = label.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "").slice(0, 40) || "reason";
  let code = base;
  for (let n = 2; taken.has(code); n += 1) code = `${base}_${n}`;
  return code;
}

export function ReasonsSettings({ initial, canEdit }: { initial: Reason[]; canEdit: boolean }) {
  const t = useTranslations("settings.reasons");
  const router = useRouter();
  const { busy, run } = useSave();
  const [items, setItems] = useState(initial);
  const dirty = useMemo(() => JSON.stringify(items) !== JSON.stringify(initial), [items, initial]);
  const invalid = items.some((r) => !r.label_en.trim() || !r.label_fa.trim());

  function update(index: number, patch: Partial<Reason>) {
    setItems((all) => all.map((r, i) => (i === index ? { ...r, ...patch } : r)));
  }

  function move(index: number, delta: number) {
    setItems((all) => {
      const next = [...all];
      const [item] = next.splice(index, 1);
      if (item) next.splice(index + delta, 0, item);
      return next;
    });
  }

  async function save() {
    const taken = new Set(items.map((r) => r.code).filter(Boolean));
    const body = items.map((r) => ({ ...r, code: r.code || codeFor(r.label_en, taken), label_en: r.label_en.trim(), label_fa: r.label_fa.trim() }));
    const ok = await run(() => api("/v1/rejection-reasons", { method: "PUT", body }));
    if (ok) router.refresh();
  }

  return (
    <Card>
      <CardHeader title={t("title")} description={t("description")} icon={<ListX className="size-5" strokeWidth={1.75} aria-hidden />} />
      <div className="hidden grid-cols-[1fr_1fr_auto_auto_auto] gap-3 border-b border-line px-5 py-2 text-xs font-medium text-muted md:grid">
        <span>{t("english")}</span>
        <span>{t("persian")}</span>
        <span>{t("candidateFacing")}</span>
        <span>{t("active")}</span>
        <span className="sr-only">{t("order")}</span>
      </div>
      <ul className="divide-y divide-line">
        {items.map((r, i) => (
          <li key={r.code || `new-${i}`} className={cn("grid gap-3 px-5 py-3 md:grid-cols-[1fr_1fr_auto_auto_auto] md:items-center", !r.active && "opacity-60")}>
            <Input aria-label={t("english")} value={r.label_en} disabled={!canEdit} onChange={(e) => update(i, { label_en: e.target.value })} dir="ltr" />
            <Input aria-label={t("persian")} value={r.label_fa} disabled={!canEdit} onChange={(e) => update(i, { label_fa: e.target.value })} dir="rtl" />
            <span className="flex items-center gap-2 text-xs md:justify-center">
              <Switch checked={r.candidate_facing} disabled={!canEdit} onChange={(on) => update(i, { candidate_facing: on })} label={t("candidateFacing")} />
              <span className="md:sr-only">{t("candidateFacing")}</span>
            </span>
            <span className="flex items-center gap-2 text-xs md:justify-center">
              <Switch checked={r.active} disabled={!canEdit} onChange={(on) => update(i, { active: on })} label={t("active")} />
              <span className="md:sr-only">{t("active")}</span>
            </span>
            <span className="flex gap-1">
              <Button size="sm" variant="ghost" aria-label={t("up")} disabled={!canEdit || i === 0} onClick={() => move(i, -1)} icon={<ArrowUp className="size-4" aria-hidden />} />
              <Button size="sm" variant="ghost" aria-label={t("down")} disabled={!canEdit || i === items.length - 1} onClick={() => move(i, 1)} icon={<ArrowDown className="size-4" aria-hidden />} />
            </span>
          </li>
        ))}
      </ul>
      {canEdit ? (
        <div className="flex flex-col gap-4 p-5">
          <Button
            size="sm"
            variant="outline"
            className="self-start"
            onClick={() => setItems((all) => [...all, { code: "", label_en: "", label_fa: "", candidate_facing: false, active: true }])}
            icon={<Plus className="size-4" aria-hidden />}
          >
            {t("add")}
          </Button>
          <p className="text-xs text-muted">{t("hint")}</p>
          <SaveBar busy={busy} disabled={!dirty || invalid} onSave={save} />
        </div>
      ) : null}
    </Card>
  );
}
