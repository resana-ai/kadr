import { buttonClass } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { formatDate, formatDateTime, formatToman } from "@resana/ui/jalali";
import { FileCheck2, FileText } from "lucide-react";
import type { Metadata } from "next";
import { notFound } from "next/navigation";
import { getLocale, getTranslations } from "next-intl/server";
import { ApprovalSteps } from "@/components/offers/approval-steps";
import { OfferActions } from "@/components/offers/offer-actions";
import { OfferStatusBadge } from "@/components/offers/status";
import { PageHeader } from "@/components/page-header";
import { Link } from "@/i18n/navigation";
import { apiGet } from "@/lib/api/server";
import { historySearch, type HistoryParams } from "@/lib/history-search";
import type { Me, OfferItem } from "@/lib/types";

type Params = Promise<{ locale: string; id: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "offers" });
  return { title: t("title") };
}

export default async function OfferPage({ params, searchParams }: { params: Params; searchParams: Promise<HistoryParams> }) {
  const { id } = await params;
  if (!/^[A-Za-z0-9_-]{1,40}$/.test(id)) notFound();
  const search = historySearch("offers", await searchParams);
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("offers");
  const jobs = await getTranslations("jobs");
  const [offer, me] = await Promise.all([apiGet<OfferItem>(`/v1/offers/${id}`), apiGet<Me>("/v1/me")]);
  const canManage = (me.capabilities["offer.manage"] ?? "none") !== "none";
  const job = locale === "en" ? offer.job_title_en || offer.job_title : offer.job_title;
  const facts = [
    { label: t("detail.salary"), value: offer.salary ? formatToman(offer.salary.amount, locale) : t("amountHidden") },
    { label: t("detail.startDate"), value: offer.start_date ? formatDate(offer.start_date, locale) : "—" },
    { label: t("detail.employment"), value: jobs.has(`employment.${offer.employment_type}`) ? jobs(`employment.${offer.employment_type}`) : offer.employment_type },
    { label: t("detail.probation"), value: offer.probation_months ? t("detail.months", { count: offer.probation_months }) : "—" },
  ];
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <PageHeader
        crumbs={[{ href: search.href(search.page), label: t("title") }]}
        eyebrow={<OfferStatusBadge status={offer.status} />}
        title={offer.candidate_name}
        description={job}
        actions={
          <>
            <OfferActions offer={offer} canManage={canManage} />
            <Link href={`/jobs/${offer.job_id}/pipeline?app=${offer.application_id}`} className={buttonClass({ variant: "ghost" })}>
              {t("detail.openApplication")}
            </Link>
          </>
        }
      />
      <ul className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        {facts.map((fact) => (
          <li key={fact.label} className="surface-card p-4">
            <p className="text-xs text-muted">{fact.label}</p>
            <p className="mt-1 text-lg font-bold">{fact.value}</p>
          </li>
        ))}
      </ul>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.6fr_1fr]">
        <Card className="overflow-hidden">
          <CardHeader title={t("detail.preview")} icon={<FileText className="size-4" strokeWidth={1.75} />} />
          {offer.preview_html ? (
            <iframe
              title={t("detail.preview")}
              sandbox=""
              srcDoc={`<!doctype html><html lang="${locale}" dir="${locale === "fa" ? "rtl" : "ltr"}"><meta charset="utf-8"><style>body{font:15px/1.8 system-ui,sans-serif;margin:24px;color:#0b1020}table{border-collapse:collapse;width:100%}th,td{border-bottom:1px solid #e5e7eb;padding:8px;text-align:start}</style>${offer.preview_html}</html>`}
              className="h-[32rem] w-full bg-white"
            />
          ) : (
            <CardBody className="text-sm text-muted">{offer.amount_hidden ? t("amountHidden") : "—"}</CardBody>
          )}
        </Card>
        <div className="flex flex-col gap-6">
          {offer.approval ? <ApprovalSteps approval={offer.approval} /> : null}
          {offer.benefits ? (
            <Card>
              <CardHeader title={t("detail.benefits")} />
              <CardBody className="whitespace-pre-line text-sm">{offer.benefits}</CardBody>
            </Card>
          ) : null}
          {offer.document_url || offer.acceptance ? (
            <Card>
              <CardHeader title={t("detail.acceptance")} icon={<FileCheck2 className="size-4" strokeWidth={1.75} />} />
              <CardBody className="flex flex-col gap-2 text-sm">
                {offer.responded_at ? <p>{formatDateTime(offer.responded_at, locale)}</p> : null}
                {offer.document_url ? (
                  <a href={offer.document_url} target="_blank" rel="noreferrer noopener" className="font-medium text-accent hover:underline">
                    {t("detail.document")}
                  </a>
                ) : null}
              </CardBody>
            </Card>
          ) : null}
        </div>
      </div>
    </div>
  );
}
