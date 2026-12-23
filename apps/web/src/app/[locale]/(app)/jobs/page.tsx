import { CopilotLauncher } from "@/components/copilot-launcher";
import { copilotEndpoint, publicRoles } from "@/lib/copilot-launcher";
import { connection } from "next/server";
import { ApplicationQueue } from "@/components/application-queue";
import { PanelHeader } from "@/components/hiring-scene";
import { buttonClass } from "@resana/ui/button";
import { EmptyState, Skeleton } from "@resana/ui/feedback";
import { formatNumber, relativeTime } from "@resana/ui/jalali";
import { ChevronLeft, MapPin, Plus, Users } from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { CanCreateJob } from "@/components/me-context";
import { JobStatusBadge } from "@/components/chips";
import { ChannelIcon } from "@/components/jobs/channel-icon";
import { JobsFilter } from "@/components/jobs/jobs-filter";
import { PipelineStrip, jobParts } from "@/components/jobs/pipeline-strip";
import { PageHeader } from "@/components/page-header";
import { Link } from "@/i18n/navigation";
import { apiGet, apiTry } from "@/lib/api/server";
import type { Me, JobListItem, Page } from "@/lib/types";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "jobs" });
  return { title: t("title") };
}

async function JobGrid({
  searchParams,
}: {
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  await connection();
  const sp = await searchParams;
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("jobs");
  const query = new URLSearchParams({ status: sp.status ?? "active", limit: "60" });
  if (sp.q) query.set("q", sp.q);
  if (sp.cursor) query.set("cursor", sp.cursor);
  const jobs = await apiGet<Page<JobListItem>>(`/v1/jobs?${query.toString()}`);
  if (jobs.items.length === 0) {
    return (
      <div className="surface-card">
        <EmptyState
          art="plane"
          title={sp.q ? t("emptySearchTitle") : t("emptyTitle")}
          description={sp.q ? t("emptySearchBody") : t("emptyBody")}
          action={
            <CanCreateJob>
              <Link href="/jobs/new" className={buttonClass({ variant: "primary" })}>
                <Plus className="size-4" aria-hidden />
                {t("new")}
              </Link>
            </CanCreateJob>
          }
        />
      </div>
    );
  }
  const base = copilotEndpoint(process.env.RESANA_HIRE_COPILOT_URL);
  const roles = publicRoles(jobs.items);
  const me = base && roles.length ? await apiTry<Me>("/v1/me") : null;
  const page = (cursor?: string | null) => {
    const next = new URLSearchParams();
    if (sp.status) next.set("status", sp.status);
    if (sp.q) next.set("q", sp.q);
    if (cursor) next.set("cursor", cursor);
    return next.size ? `/jobs?${next.toString()}` : "/jobs";
  };
  return (
    <>
      <CopilotLauncher
        base={base}
        org={me?.org.id}
        items={roles.map((value) => ({ value, label: value }))}
        persian={locale === "fa"}
      />
      <p role="status" className="mb-3 text-sm tabular-nums text-muted">
        {formatNumber(jobs.total ?? jobs.items.length, locale)}{" "}
        {locale === "fa" ? "آگهی" : jobs.total === 1 ? "job" : "jobs"}
      </p>
      <ul className="surface-card motion-list divide-y divide-line overflow-hidden">
        {jobs.items.map((job) => (
          <li key={job.id}>
            <Link
              href={job.status === "draft" ? `/jobs/${job.id}/edit` : `/jobs/${job.id}/pipeline`}
              className="group grid grid-cols-1 items-center gap-x-5 gap-y-3 px-5 py-4 transition-colors hover:bg-surface-2/70 lg:grid-cols-[minmax(0,1fr)_minmax(0,0.85fr)_minmax(0,0.7fr)_1.25rem] xl:grid-cols-[minmax(0,1fr)_16rem_12rem_1.25rem] xl:gap-x-8"
            >
              <div className="min-w-0">
                <h2
                  className="text-[0.9375rem] font-semibold [overflow-wrap:anywhere] group-hover:text-accent"
                  title={job.title}
                >
                  {job.title}
                </h2>
                <p className="mt-1.5 flex flex-wrap items-center gap-x-2 gap-y-1 text-sm text-muted">
                  <JobStatusBadge status={job.status} />
                  <span className="inline-flex min-w-0 items-center gap-1 [overflow-wrap:anywhere]">
                    <MapPin className="size-3.5 shrink-0" strokeWidth={1.75} aria-hidden />
                    {[job.city ?? job.location, t(`remote.${job.remote_type}`), job.department]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                </p>
              </div>
              <div className="flex min-w-0 flex-col gap-2">
                <PipelineStrip label={t("pipelineStrip")} parts={jobParts(job)} />
                <dl className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted">
                  <div className="flex items-baseline gap-1">
                    <dd className="font-semibold tabular-nums text-fg">
                      {formatNumber(job.counts.total, locale)}
                    </dd>
                    <dt>{t("counts.total")}</dt>
                  </div>
                  <div className="flex items-baseline gap-1">
                    <dd className="font-semibold tabular-nums text-fg">
                      {formatNumber(job.counts.new, locale)}
                    </dd>
                    <dt>{t("counts.new")}</dt>
                  </div>
                  <div className="flex items-baseline gap-1">
                    <dd className="font-semibold tabular-nums text-accent">
                      {formatNumber(job.counts.needs_review, locale)}
                    </dd>
                    <dt>{t("counts.review")}</dt>
                  </div>
                </dl>
              </div>
              <div className="flex min-w-0 flex-col gap-1.5 text-xs text-muted [overflow-wrap:anywhere]">
                <span className="flex items-center gap-1.5">
                  <Users className="size-3.5 shrink-0" strokeWidth={1.75} aria-hidden />
                  <span className="tabular-nums">
                    {t("hired", {
                      hired: formatNumber(job.hired_count, locale),
                      headcount: formatNumber(job.headcount, locale),
                    })}
                  </span>
                </span>
                <ul className="flex flex-wrap items-center gap-1.5" aria-label={t("channels")}>
                  {job.channels.slice(0, 5).map((c) => (
                    <li
                      key={c.id}
                      title={`${c.label} · ${formatNumber(c.applies, locale)}`}
                      className="grid size-5 place-items-center text-muted"
                    >
                      <ChannelIcon channel={c.channel} className="size-3.5" />
                    </li>
                  ))}
                  {job.channels.length > 0 ? <li>{t("channelCount", { count: job.channels.length })}</li> : null}
                  {job.channels.length === 0 ? <li>{t("noChannels")}</li> : null}
                </ul>
                <time dateTime={job.updated_at}>
                  {t("updated", { when: relativeTime(job.updated_at, locale) })}
                </time>
              </div>
              <ChevronLeft
                className="size-4 text-muted transition-transform group-hover:text-fg max-lg:hidden ltr:rotate-180"
                aria-hidden
              />
            </Link>
          </li>
        ))}
      </ul>
      {sp.cursor || jobs.next_cursor ? (
        <nav
          aria-label={locale === "fa" ? "صفحه‌های فهرست آگهی‌ها" : "Job list pages"}
          className="mt-4 flex items-center justify-between gap-3"
        >
          {sp.cursor ? (
            <Link href={page()} className={buttonClass({ variant: "ghost" })}>
              {locale === "fa" ? "صفحه‌ی اول" : "First page"}
            </Link>
          ) : (
            <span />
          )}
          {jobs.next_cursor ? (
            <Link href={page(jobs.next_cursor)} className={buttonClass({ variant: "outline" })}>
              {locale === "fa" ? "صفحه‌ی بعد" : "Next page"}
              <ChevronLeft className="size-4 ltr:rotate-180" aria-hidden />
            </Link>
          ) : null}
        </nav>
      ) : null}
    </>
  );
}

function GridSkeleton() {
  return (
    <div className="surface-card divide-y divide-line overflow-hidden">
      {Array.from({ length: 5 }, (_, i) => (
        <div key={i} className="px-5 py-4">
          <Skeleton className="h-5 w-64 max-w-full" />
          <Skeleton className="mt-2 h-4 w-40" />
        </div>
      ))}
    </div>
  );
}

export default async function JobsPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Record<string, string | undefined>>;
}) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "jobs" });
  return (
    <div className="mx-auto max-w-7xl">
      <PanelHeader initial={0}>
        <PageHeader
          title={t("title")}
          description={t("description")}
          actions={
            <div className="flex flex-wrap items-center gap-3">
              {process.env.RESANA_DISCOVERY_URL && (
                <a
                  href={process.env.RESANA_DISCOVERY_URL}
                  className="rounded-control px-3 py-2 text-sm font-medium underline-offset-4 hover:underline focus-visible:outline-2"
                >
                  {locale === "fa" ? "دیدن بازار کار" : "Explore the job market"}
                </a>
              )}
              <CanCreateJob>
                <Link href="/jobs/new" className={buttonClass({ variant: "primary" })}>
                  <Plus className="size-4" aria-hidden />
                  {t("new")}
                </Link>
              </CanCreateJob>
            </div>
          }
        />
      </PanelHeader>
      <Suspense fallback={null}>
        <ApplicationQueue preview />
      </Suspense>
      <Suspense fallback={<div className="mb-5 h-10" />}>
        <JobsFilter />
      </Suspense>
      <Suspense fallback={<GridSkeleton />}>
        <JobGrid searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
