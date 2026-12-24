"use client";

import { Button } from "@resana/ui/button";
import { Card, CardHeader } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/feedback";
import { Check, FileSearch, Quote, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { useSave } from "@/components/settings/use-save";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { useShowValue } from "./application-fields";
import type { ProposedValue } from "./types";

export function ProposedValues({ initial }: { initial: ProposedValue[] }) {
  const t = useTranslations("customFields");
  const locale = useLocale();
  const show = useShowValue();
  const { busy, run } = useSave();
  const [items, setItems] = useState(initial);

  async function decide(item: ProposedValue, value: ProposedValue["value"]) {
    const done = await run(() => api(`/v1/applications/${item.application_id}/fields/${item.field.id}`, { method: "PUT", body: { value } }), value === null ? t("cleared") : t("confirmed"));
    if (done) setItems((all) => all.filter((i) => i !== item));
  }

  return (
    <Card>
      <CardHeader title={t("waiting")} description={t("waitingHint")} icon={<FileSearch className="size-5" strokeWidth={1.75} aria-hidden />} />
      {items.length === 0 ? (
        <EmptyState title={t("nothingWaiting")} />
      ) : (
        <ul className="divide-y divide-line">
          {items.map((item) => (
            <li key={`${item.application_id}-${item.field.id}`} className="flex flex-wrap items-start gap-3 px-5 py-4 text-sm">
              <div className="min-w-0 flex-1 basis-64">
                <p>
                  <Link href={`/jobs/${item.job_id}/pipeline?app=${item.application_id}`} className="font-semibold hover:underline">
                    {item.name}
                  </Link>
                  <span className="text-muted"> · {locale === "fa" ? item.job_title : (item.job_title_en ?? item.job_title)}</span>
                </p>
                <p className="mt-1">
                  <span className="text-muted">{locale === "fa" ? item.field.label : (item.field.label_en ?? item.field.label)}: </span>
                  <span className="font-semibold">{show(item.field.kind, item.value)}</span>
                </p>
                {item.quote ? (
                  <blockquote className="mt-1 flex gap-2 text-xs leading-6 text-muted">
                    <Quote className="mt-1 size-3.5 shrink-0" strokeWidth={1.75} aria-hidden />
                    {item.quote}
                  </blockquote>
                ) : null}
              </div>
              <div className="flex gap-2">
                <Button size="sm" variant="outline" disabled={busy} onClick={() => void decide(item, item.value)} icon={<Check className="size-4" aria-hidden />}>
                  {t("correct")}
                </Button>
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => void decide(item, null)} icon={<X className="size-4" aria-hidden />}>
                  {t("wrong")}
                </Button>
              </div>
            </li>
          ))}
        </ul>
      )}
    </Card>
  );
}
