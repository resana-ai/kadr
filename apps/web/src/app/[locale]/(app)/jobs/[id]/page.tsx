import { notFound } from "next/navigation";
import { validSegments } from "@/lib/route-segments";
import { Badge } from "@resana/ui/badge";
import { buttonClass } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Funnel } from "@resana/ui/charts";
import { Avatar, EmptyState, Skeleton } from "@resana/ui/feedback";
import { formatNumber, formatToman } from "@resana/ui/jalali";
import { ArrowLeft, CheckCircle2, CircleAlert, ExternalLink, Mail, Megaphone, ShieldCheck, Target, UserPlus, Users } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { PublicationBadge } from "@/components/chips";
import { CopyButton } from "@/components/copy-button";
import { ChannelIcon } from "@/components/jobs/channel-icon";
import { InboundAddressButton } from "@/components/jobs/inbound-address";
import { NextSteps } from "@/components/next-steps";
import { Link } from "@/i18n/navigation";
import { apiGet, apiTry } from "@/lib/api/server";
import type { Job, Publication } from "@/lib/types";

interface FunnelReport {
  funnel: { stage_category: string; count: number; conversion: number | null }[];
  total: number;
}

async function Overview({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!validSegments([id])) notFound();
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("job.overview");
  const cats = await getTranslations("stageCategory");
  const [job, pubs, funnel] = await Promise.all([
    apiGet<Job>(`/v1/jobs/${id}`, { concealForbidden: true }),
    apiGet<{ items: Publication[] }>(`/v1/jobs/${id}/publications`, { concealForbidden: true }),
    apiTry<FunnelReport>(`/v1/reports/funnel?job_id=${encodeURIComponent(id)}`),
  ]);
  const confirmed = Boolean(job.criteria_confirmed_by);
  const salary = job.salary.min?.amount || job.salary.max?.amount;
  return (
    <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
      <div className="flex flex-col gap-6">
        <NextSteps jobId={id} />
        <Card>
          <CardHeader
            title={t("funnel")}
            description={t("funnelHint", { total: formatNumber(funnel?.total ?? 0, locale) })}
            icon={<Target className="size-5" strokeWidth={1.75} aria-hidden />}
            action={
              <Link href={`/jobs/${id}/pipeline`} className={buttonClass({ variant: "soft", size: "sm" })}>
                {t("openPipeline")}
                <ArrowLeft className="size-4 ltr:rotate-180" aria-hidden />
              </Link>
            }
          />
          <CardBody>
            {funnel && funnel.total > 0 ? (
              <Funnel
                label={t("funnel")}
                locale={locale}
                steps={funnel.funnel.map((s) => ({ label: cats(s.stage_category), count: s.count, conversion: s.conversion }))}
              />
            ) : (
              <EmptyState art="people" title={t("noApplicantsTitle")} description={t("noApplicantsBody")} className="py-8"
                action={
                  <Link href="/quick-add" className={buttonClass({ variant: "outline" })}>
                    <UserPlus className="size-4" strokeWidth={1.75} aria-hidden />
                    {t("addApplicant")}
                  </Link>
                }
              />
            )}
          </CardBody>
        </Card>
        <Card>
          <CardHeader
            title={t("channels")}
            icon={<Megaphone className="size-5" strokeWidth={1.75} aria-hidden />}
            action={
              <Link href={`/jobs/${id}/publish`} className={buttonClass({ variant: "outline", size: "sm" })}>
                {t("manageChannels")}
              </Link>
            }
          />
          {pubs.items.length === 0 ? (
            <EmptyState art="plane"
              title={t("notPublishedTitle")}
              description={t("notPublishedBody")}
              action={
                <Link href={`/jobs/${id}/publish`} className={buttonClass({ variant: "primary" })}>
                  {t("publishNow")}
                </Link>
              }
              className="py-8"
            />
          ) : (
            <div className="overflow-x-auto" role="region" tabIndex={0} aria-label={t("channels")}>
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-line text-xs text-muted">
                    <th scope="col" className="px-5 py-2.5 text-start font-medium">{t("channel")}</th>
                    <th scope="col" className="px-3 py-2.5 text-start font-medium">{t("status")}</th>
                    <th scope="col" className="px-3 py-2.5 text-end font-medium">{t("clicks")}</th>
                    <th scope="col" className="px-3 py-2.5 text-end font-medium">{t("applies")}</th>
                    <th scope="col" className="px-5 py-2.5 text-end font-medium">{t("link")}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {pubs.items.map((p) => (
                    <tr key={p.id}>
                      <td className="px-5 py-3">
                        <span className="flex items-center gap-2 font-medium">
                          <span className="grid size-7 place-items-center rounded-full bg-fg/5 text-muted">
                            <ChannelIcon channel={p.channel} className="size-3.5" />
                          </span>
                          {p.label}
                        </span>
                      </td>
                      <td className="px-3 py-3">
                        <PublicationBadge status={p.status} />
                      </td>
                      <td className="px-3 py-3 text-end tabular-nums">{p.stats.unknown ? "—" : formatNumber(p.stats.clicks, locale)}</td>
                      <td className="px-3 py-3 text-end font-bold tabular-nums">{formatNumber(p.stats.applies, locale)}</td>
                      <td className="px-5 py-3 text-end">
                        {p.url ? (
                          <a href={p.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sky-700 hover:underline dark:text-sky">
                            {t("view")}
                            <ExternalLink className="size-3.5" aria-hidden />
                          </a>
                        ) : (
                          <CopyButton value={p.tracking_url} label={t("copyTracking")} />
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>
      <div className="flex flex-col gap-6">
        <Card>
          <CardHeader
            title={t("criteria")}
            icon={<ShieldCheck className="size-5" strokeWidth={1.75} aria-hidden />}
            action={
              <Link href={`/jobs/${id}/edit#criteria`} className={buttonClass({ variant: "ghost", size: "sm" })}>
                {t("edit")}
              </Link>
            }
          />
          <CardBody className="flex flex-col gap-3">
            <p className="flex items-center gap-2 text-sm">
              {confirmed ? (
                <CheckCircle2 className="size-4 text-success" strokeWidth={1.75} aria-hidden />
              ) : (
                <CircleAlert className="size-4 text-copper-700 dark:text-copper" strokeWidth={1.75} aria-hidden />
              )}
              {confirmed ? t("criteriaConfirmed") : t("criteriaPending")}
            </p>
            <ul className="flex flex-wrap gap-2">
              {job.criteria.slice(0, 10).map((c) => (
                <li key={c.id} className="min-w-0 max-w-full">
                  <Badge
                    dir="auto"
                    tone={c.kind === "must" ? "violet" : "neutral"}
                    className="h-auto! max-w-full whitespace-normal! py-1 leading-5 [overflow-wrap:anywhere]"
                  >
                    {c.text}
                  </Badge>
                </li>
              ))}
            </ul>
            {job.knockouts.length ? (
              <p className="text-xs text-muted">{t("knockouts", { count: job.knockouts.length })}</p>
            ) : null}
          </CardBody>
        </Card>
        <Card>
          <CardHeader
            title={t("team")}
            icon={<Users className="size-5" strokeWidth={1.75} aria-hidden />}
            action={
              <Link href={`/jobs/${id}/team`} className={buttonClass({ variant: "ghost", size: "sm" })}>
                {t("edit")}
              </Link>
            }
          />
          <ul className="divide-y divide-line">
            {job.team.map((m) => (
              <li key={m.user_id} className="flex items-center gap-3 px-5 py-3">
                <Avatar name={m.name} size={32} />
                <span className="min-w-0 flex-1">
                  <span className="block truncate text-sm font-semibold">{m.name}</span>
                  <span className="block text-xs text-muted">{t(`teamRoles.${m.role_in_job}`)}</span>
                </span>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <CardBody className="flex flex-col gap-3 text-sm">
            <div className="flex items-center justify-between gap-3">
              <span className="text-muted">{t("headcount")}</span>
              <span className="font-bold tabular-nums">
                {formatNumber(job.hired_count, locale)}/{formatNumber(job.headcount, locale)}
              </span>
            </div>
            <div className="flex items-center justify-between gap-3">
              <span className="text-muted">{t("salary")}</span>
              <span className="font-bold">
                {salary
                  ? `${job.salary.min ? formatToman(job.salary.min.amount, locale) : "…"} – ${job.salary.max ? formatToman(job.salary.max.amount, locale) : "…"}`
                  : t("notSet")}
              </span>
            </div>
            {job.careers_url ? (
              <div className="flex items-center justify-between gap-3">
                <span className="text-muted">{t("careersPage")}</span>
                <a href={job.careers_url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-1 text-sky-700 hover:underline dark:text-sky">
                  {t("view")}
                  <ExternalLink className="size-3.5" aria-hidden />
                </a>
              </div>
            ) : null}
            {job.inbound_address ? (
              <div className="flex items-center justify-between gap-3">
                <span className="flex items-center gap-1.5 text-muted">
                  <Mail className="size-4" strokeWidth={1.75} aria-hidden />
                  {t("inbound")}
                </span>
                <CopyButton value={job.inbound_address} label={job.inbound_address} />
              </div>
            ) : job.capabilities.manage ? (
              <div className="flex flex-col gap-2 rounded-xl bg-surface-2 p-3">
                <span className="flex items-center gap-1.5 font-medium">
                  <Mail className="size-4 text-muted" strokeWidth={1.75} aria-hidden />
                  {t("inbound")}
                </span>
                <span className="text-xs text-muted">{t("inboundHint")}</span>
                <span>
                  <InboundAddressButton jobId={job.id} />
                </span>
              </div>
            ) : null}
          </CardBody>
        </Card>
      </div>
    </div>
  );
}

export default function JobOverviewPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense
      fallback={
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
          <Skeleton className="h-96 rounded-card" />
          <Skeleton className="h-96 rounded-card" />
        </div>
      }
    >
      <Overview params={params} />
    </Suspense>
  );
}
