"use client";

import { Skeleton } from "@resana/ui/feedback";
import { formatNumber, formatToman } from "@resana/ui/jalali";
import { SectionTitle } from "@resana/ui/section-title";
import { useQuery } from "@tanstack/react-query";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { api } from "@/lib/api/browser";

type Relation = "below" | "inside" | "above" | null;

interface PayCheckResult {
  amount: number;
  job: { min: number | null; max: number | null; relation: Relation } | null;
  company: { count: number; median: number | null; enough: boolean };
  market: { status: string; min?: number; max?: number; relation?: Relation; role?: string; role_en?: string | null; answers?: string | null; url?: string | null };
  steps: { name: string; when: string; no_active_approver: boolean }[];
}

export function PayCheck({ applicationId, amount }: { applicationId: string; amount: number }) {
  const t = useTranslations("payCheck");
  const locale = useLocale() as "fa" | "en";
  const [asked, setAsked] = useState(amount);
  useEffect(() => {
    const timer = setTimeout(() => setAsked(amount), 500);
    return () => clearTimeout(timer);
  }, [amount]);
  const check = useQuery({
    queryKey: ["pay-check", applicationId, asked],
    queryFn: () => api<PayCheckResult>(`/v1/applications/${applicationId}/pay-check?amount=${asked}`),
    enabled: asked > 0,
    retry: false,
  });
  if (!asked) return null;
  if (check.isPending) return <Skeleton className="h-24 rounded-xl" />;
  if (check.isError) return <p className="text-sm text-muted">{t("failed")}</p>;
  const { job, company, market, steps } = check.data;
  const range = (min?: number | null, max?: number | null) =>
    min && max ? t("range", { min: formatToman(min, locale), max: formatToman(max, locale) }) : min ? t("from", { min: formatToman(min, locale) }) : t("upTo", { max: formatToman(max ?? 0, locale) });
  const rows = [
    { label: t("job"), value: job ? range(job.min, job.max) : t("noRange"), relation: job?.relation ?? null },
    { label: t("company"), value: company.enough && company.median ? t("median", { amount: formatToman(company.median, locale), count: formatNumber(company.count, locale) }) : t("tooFew", { count: formatNumber(company.count, locale) }), relation: null },
    { label: t("market"), value: market.status === "ok" ? range(market.min, market.max) : t(`status.${market.status}`), relation: market.relation ?? null },
  ];
  return (
    <section aria-live="polite" className="rounded-xl border border-line bg-surface-2 p-4 text-sm">
      <SectionTitle as="h3" className="font-semibold">{t("title")}</SectionTitle>
      <dl className="mt-3 flex flex-col gap-2">
        {rows.map((row) => (
          <div key={row.label} className="flex flex-wrap justify-between gap-x-4 gap-y-0.5">
            <dt className="text-muted">{row.label}</dt>
            <dd className="text-end">
              {row.value}
              {row.relation ? <span className="block text-xs text-muted">{t(`relation.${row.relation}`)}</span> : null}
            </dd>
          </div>
        ))}
      </dl>
      {market.status === "ok" && market.url ? (
        <a href={market.url} target="_blank" rel="noreferrer noopener" className="mt-2 inline-block text-xs underline">
          {t("source", { role: (locale === "en" ? market.role_en : null) ?? market.role ?? "" })}
        </a>
      ) : null}
      {steps.length ? <p className="mt-3 border-t border-line pt-3">{t("steps", { names: steps.map((s) => s.name).join(locale === "fa" ? "، " : ", ") })}</p> : null}
    </section>
  );
}
