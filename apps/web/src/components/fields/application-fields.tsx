"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Skeleton } from "@resana/ui/feedback";
import { formatDate, formatNumber } from "@resana/ui/jalali";
import { useToast } from "@resana/ui/toast";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, FileSearch, Pencil, Quote, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { api } from "@/lib/api/browser";
import type { ApplicationField, FieldValue } from "./types";
import { ValueInput } from "./value-input";

interface Answer {
  items: ApplicationField[];
  can_edit?: boolean;
  available?: boolean;
  asked?: number;
  found?: number;
}

function asText(value: FieldValue): string {
  return value === null ? "" : typeof value === "boolean" ? (value ? "yes" : "no") : String(value);
}

export function useShowValue() {
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  return (kind: string, value: FieldValue) => {
    if (value === null || value === "") return "—";
    if (typeof value === "boolean") return value ? common("yes") : common("no");
    if (typeof value === "number") return formatNumber(value, locale);
    return kind === "date" ? formatDate(value, locale) : value;
  };
}

export function ApplicationFields({ applicationId }: { applicationId: string }) {
  const t = useTranslations("customFields");
  const common = useTranslations("common");
  const locale = useLocale();
  const toast = useToast();
  const client = useQueryClient();
  const show = useShowValue();
  const key = ["application-fields", applicationId];
  const query = useQuery({ queryKey: key, queryFn: () => api<Answer>(`/v1/applications/${applicationId}/fields`) });
  const [editing, setEditing] = useState<{ id: string; value: string } | null>(null);
  const failed = (error: Error) => toast.push({ tone: "error", title: common("errorTitle"), description: error.message });
  const store = (out: Answer) => client.setQueryData<Answer>(key, (old) => ({ ...out, can_edit: old?.can_edit ?? false }));
  const save = useMutation({
    mutationFn: ({ id, value }: { id: string; value: string }) => api<Answer>(`/v1/applications/${applicationId}/fields/${id}`, { method: "PUT", body: { value: value === "" ? null : value } }),
    onSuccess: (out) => {
      store(out);
      setEditing(null);
    },
    onError: failed,
  });
  const read = useMutation({
    mutationFn: () => api<Answer>(`/v1/applications/${applicationId}/fields/read`, { body: {} }),
    onSuccess: (out) => {
      store(out);
      toast.push(out.available === false ? { tone: "error", title: t("readOff") } : { tone: "success", title: t("readDone", { found: out.found ?? 0, asked: out.asked ?? 0 }) });
    },
    onError: failed,
  });

  if (query.isLoading) return <Skeleton className="h-24" />;
  if (query.error || !query.data?.items.length) return null;
  const canEdit = Boolean(query.data.can_edit);
  return (
    <section aria-labelledby="own-fields" className="flex flex-col gap-2">
      <div className="flex items-center justify-between gap-2">
        <h4 id="own-fields" className="font-bold">
          {t("onApplication")}
        </h4>
        {canEdit && query.data.items.some((i) => i.field.from_resume && i.status !== "confirmed") ? (
          <Button size="sm" variant="ghost" loading={read.isPending} onClick={() => read.mutate()} icon={<FileSearch className="size-4" strokeWidth={1.75} aria-hidden />}>
            {t("readNow")}
          </Button>
        ) : null}
      </div>
      <dl className="divide-y divide-line rounded-xl border border-line">
        {query.data.items.map(({ field, value, status, quote, page }) => {
          const label = locale === "fa" ? field.label : (field.label_en ?? field.label);
          const open = editing?.id === field.id;
          return (
            <div key={field.id} className="p-3 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <dt className="min-w-0 flex-1 text-muted">{label}</dt>
                {open ? (
                  <dd className="flex w-full items-center gap-2 sm:w-auto">
                    <ValueInput field={field} label={label} value={editing.value} onChange={(next) => setEditing({ id: field.id, value: next })} />
                    <Button size="sm" variant="primary" loading={save.isPending} onClick={() => save.mutate(editing)}>
                      {common("save")}
                    </Button>
                    <Button size="sm" variant="ghost" aria-label={common("cancel")} onClick={() => setEditing(null)} icon={<X className="size-4" aria-hidden />} />
                  </dd>
                ) : (
                  <dd className="flex items-center gap-2 font-medium">
                    {show(field.kind, value)}
                    {status === "proposed" ? <Badge>{t("toCheck")}</Badge> : null}
                    {status === "not_found" ? <span className="text-xs font-normal text-muted">{t("notFound")}</span> : null}
                    {canEdit && status === "proposed" ? (
                      <Button size="sm" variant="outline" disabled={save.isPending} onClick={() => save.mutate({ id: field.id, value: asText(value) })} icon={<Check className="size-4" aria-hidden />}>
                        {t("correct")}
                      </Button>
                    ) : null}
                    {canEdit ? (
                      <Button size="sm" variant="ghost" aria-label={t("change", { label })} onClick={() => setEditing({ id: field.id, value: asText(value) })} icon={<Pencil className="size-3.5" aria-hidden />} />
                    ) : null}
                  </dd>
                )}
              </div>
              {quote ? (
                <blockquote className="mt-2 flex gap-2 text-xs leading-6 text-muted">
                  <Quote className="mt-1 size-3.5 shrink-0" strokeWidth={1.75} aria-hidden />
                  <span>
                    {quote}
                    {page ? ` (${t("page", { page })})` : ""}
                  </span>
                </blockquote>
              ) : null}
            </div>
          );
        })}
      </dl>
    </section>
  );
}
