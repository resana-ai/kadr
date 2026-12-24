"use client";

import { Badge } from "@resana/ui/badge";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Input } from "@resana/ui/input";
import { formatDate } from "@resana/ui/jalali";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { api } from "@/lib/api/browser";
import { SaveBar } from "./save-bar";
import { useSave } from "./use-save";

interface Retention {
  rejected_months: number;
  pool_months: number;
  hired_export_days: number;
}
interface Dsr {
  id: string;
  kind: string;
  status: string;
  due_at: string;
  candidates: number;
  created_at: string;
}

export function PrivacySettings({ retention, dsr, canEdit }: { retention: Retention | null; dsr: Dsr[]; canEdit: boolean }) {
  const t = useTranslations("settings.privacy");
  const s = useTranslations("settings");
  const locale = useLocale() as "fa" | "en";
  const [data, setData] = useState(retention);
  const [dirty, setDirty] = useState(false);
  const { busy, run } = useSave();

  function set(key: keyof Retention, value: number) {
    setData((d) => (d ? { ...d, [key]: value } : d));
    setDirty(true);
  }

  async function save() {
    if (!data) return;
    const next = await run(() => api<Retention>("/v1/privacy/retention-policy", { method: "PUT", body: data }));
    if (next) setDirty(false);
  }

  const fields: [keyof Retention, string, number, number][] = [
    ["rejected_months", t("rejectedMonths"), 1, 60],
    ["pool_months", t("poolMonths"), 1, 60],
    ["hired_export_days", t("hiredDays"), 7, 365],
  ];

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader title={t("retention")} description={canEdit ? undefined : s("adminOnly")} />
        {data ? (
        <CardBody className="flex flex-col gap-4">
          <div className="grid gap-4 sm:grid-cols-3">
            {fields.map(([key, label, min, max]) => (
              <label key={key} className="flex flex-col gap-1.5 text-sm font-medium">
                {label}
                <Input type="number" min={min} max={max} value={String(data[key])} disabled={!canEdit} onChange={(e) => set(key, Number(e.target.value))} />
              </label>
            ))}
          </div>
          {canEdit ? <SaveBar busy={busy} disabled={!dirty} onSave={save} /> : null}
        </CardBody>
        ) : (
          <CardBody className="text-sm text-muted">{t("retentionHidden")}</CardBody>
        )}
      </Card>
      <Card>
        <CardHeader title={t("dsr")} />
        {dsr.length === 0 ? (
          <CardBody className="text-sm text-muted">{t("noDsr")}</CardBody>
        ) : (
          <ul className="divide-y divide-line text-sm">
            {dsr.map((d) => (
              <li key={d.id} className="flex flex-wrap items-center gap-3 px-5 py-3">
                <Badge tone="violet">{t.has(`kind.${d.kind}`) ? t(`kind.${d.kind}`) : d.kind}</Badge>
                <span>{t("matched", { count: d.candidates })}</span>
                <span className="text-muted">{t("due", { date: formatDate(d.due_at, locale) })}</span>
                <Badge tone={d.status === "completed" ? "success" : "neutral"} className="ms-auto">
                  {d.status}
                </Badge>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
