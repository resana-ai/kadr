import { publicRoles } from "@/lib/copilot-launcher";
import { PanelHeader } from "@/components/hiring-scene";
import { connection } from "next/server";
import { Badge } from "@resana/ui/badge";
import { buttonClass } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import {
  CountUp,
  EmptyState,
  Ledger,
  LedgerCell,
  LedgerFigure,
  Skeleton,
} from "@resana/ui/feedback";
import { formatDate, formatDateTime, formatNumber } from "@resana/ui/jalali";
import {
  ArrowLeft,
  BadgeCheck,
  BriefcaseBusiness,
  CalendarClock,
  ClipboardCheck,
  Hourglass,
  MessageSquareWarning,
  Plus,
  Upload,
  UserPlus,
} from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { JobStatusBadge } from "@/components/chips";
import { BriefingSkeleton, CopilotBriefing } from "@/components/copilot-briefing";
import { PipelineStrip, jobParts } from "@/components/jobs/pipeline-strip";
import { NextSteps, type NextStepList } from "@/components/next-steps";
import { Link } from "@/i18n/navigation";
import { apiGet, apiTry } from "@/lib/api/server";
import type { JobListItem, Me, Page, Tasks } from "@/lib/types";

export async function generateMetadata({
  params,
}: {
  params: Promise<{ locale: string }>;
}): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "dashboard" });
  return { title: t("title") };
}

async function Dashboard() {
  await connection();
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("dashboard");
  const [me, tasks, jobs, steps] = await Promise.all([
    apiGet<Me>("/v1/me"),
    apiGet<Tasks>("/v1/me/tasks"),
    apiGet<Page<JobListItem>>("/v1/jobs?status=active&limit=8"),
    apiTry<NextStepList>("/v1/me/next-steps"),
  ]);
  const canImport = (me.capabilities["candidates.merge_import"] ?? "none") !== "none";
  const canCreate = (me.capabilities["job.create_draft"] ?? "none") !== "none";
  const first = me.user.name.split(" ")[0] ?? me.user.name;
  const stats = [
    { key: "reviews", value: tasks.reviews_waiting, icon: ClipboardCheck, href: "/jobs" },
    {
      key: "scorecards",
      value: tasks.scorecards_pending.length,
      icon: MessageSquareWarning,
      href: "/interviews",
    },
    {
      key: "approvals",
      value: tasks.approvals_waiting + tasks.drafts_waiting,
      icon: BadgeCheck,
      href: "/approvals",
    },
    { key: "stale", value: tasks.stale_applications, icon: Hourglass, href: "/jobs" },
  ] as const;
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <section className="pt-1">
        <PanelHeader>
          <div className="flex flex-col gap-5 xl:flex-row xl:flex-wrap xl:items-end xl:justify-between">
            <div className="min-w-0">
              <p className="eyebrow text-muted">
                {formatDate(new Date(), locale, { weekday: "long" })}
              </p>
              <h1 className="mt-2 text-[2rem] font-bold leading-tight tracking-[-0.03em] sm:text-[2.5rem]">
                {t("greeting", { name: first })}
              </h1>
              <p className="mt-2 max-w-xl text-pretty text-muted">
                {tasks.reviews_waiting + tasks.scorecards_pending.length + tasks.approvals_waiting >
                0
                  ? t("summary", {
                      reviews: tasks.reviews_waiting,
                      scorecards: tasks.scorecards_pending.length,
                      approvals: tasks.approvals_waiting + tasks.drafts_waiting,
                    })
                  : t("allClear")}
              </p>
            </div>
            <div className="flex flex-wrap gap-2 lg:shrink-0 lg:flex-nowrap">
              {canCreate ? (
                <Link href="/jobs/new" className={buttonClass({ variant: "primary" })}>
                  <Plus className="size-4" aria-hidden />
                  {t("newJob")}
                </Link>
              ) : null}
              {canImport ? (
                <>
                  <Link href="/quick-add" className={buttonClass({ variant: "outline" })}>
                    <UserPlus className="size-4" aria-hidden />
                    {t("quickAdd")}
                  </Link>
                  <Link href="/imports" className={buttonClass({ variant: "ghost" })}>
                    <Upload className="size-4" aria-hidden />
                    {t("import")}
                  </Link>
                </>
              ) : null}
            </div>
          </div>
        </PanelHeader>
        <div className="mt-7">
          <Suspense fallback={<BriefingSkeleton />}>
            <CopilotBriefing orgId={me.org.id} locale={locale} roles={publicRoles(jobs.items)} />
          </Suspense>
        </div>
        <Ledger className="mt-5">
          {stats.map(({ key, value, icon: Icon, href }) => (
            <LedgerCell key={key}>
              <Link href={href} className="group block h-full transition-colors hover:bg-surface-2">
                <LedgerFigure
                  label={t(`stats.${key}`)}
                  value={<CountUp value={value} locale={locale} />}
                  hint={t(`statHints.${key}`)}
                  icon={<Icon strokeWidth={1.75} aria-hidden />}
                  dim={value === 0}
                />
              </Link>
            </LedgerCell>
          ))}
        </Ledger>
      </section>

      <NextSteps initial={steps ?? undefined} />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.6fr_1fr]">
        <Card>
          <CardHeader
            title={t("myJobs")}
            description={t("myJobsHint")}
            icon={<BriefcaseBusiness className="size-5" strokeWidth={1.75} aria-hidden />}
            action={
              <Link href="/jobs" className={buttonClass({ variant: "ghost", size: "sm" })}>
                {t("allJobs")}
                <ArrowLeft className="size-4 ltr:rotate-180" aria-hidden />
              </Link>
            }
          />
          {jobs.items.length === 0 ? (
            <EmptyState
              art="plane"
              title={t("noJobsTitle")}
              description={t("noJobsBody")}
              action={canCreate ? (
                <Link href="/jobs/new" className={buttonClass({ variant: "primary" })}>
                  {t("newJob")}
                </Link>
              ) : null}
            />
          ) : (
            <ul className="motion-list divide-y divide-line">
              {jobs.items.map((job) => (
                <li key={job.id}>
                  <Link
                    href={`/jobs/${job.id}/pipeline`}
                    className="flex flex-col gap-3 px-5 py-4 transition-colors hover:bg-fg/[0.02] sm:flex-row sm:items-center"
                  >
                    <div className="min-w-0 flex-1">
                      <p className="truncate font-semibold">{job.title}</p>
                      <p className="mt-1.5 flex flex-wrap items-center gap-2 text-sm text-muted">
                        <JobStatusBadge status={job.status} />
                        <span>{[job.city, job.department].filter(Boolean).join(" · ")}</span>
                      </p>
                    </div>
                    <div className="flex shrink-0 flex-col gap-2 sm:w-64">
                      <PipelineStrip label={t("pipelineStrip")} parts={jobParts(job)} />
                      <span className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
                        <span>
                          <span className="font-semibold tabular-nums text-fg">
                            {formatNumber(job.counts.new, locale)}
                          </span>{" "}
                          {t("new")}
                        </span>
                        <span>
                          <span className="font-semibold tabular-nums text-fg">
                            {formatNumber(job.counts.needs_review, locale)}
                          </span>{" "}
                          {t("needsReview")}
                        </span>
                        <span className="ms-auto tabular-nums">
                          {t("hired")} {formatNumber(job.hired_count, locale)}/
                          {formatNumber(job.headcount, locale)}
                        </span>
                      </span>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader
              title={t("upcoming")}
              icon={<CalendarClock className="size-5" strokeWidth={1.75} aria-hidden />}
            />
            <CardBody className="p-0">
              {tasks.upcoming_interviews.length === 0 ? (
                <EmptyState art="calendar" title={t("noInterviews")} className="py-7" />
              ) : (
                <ul className="divide-y divide-line">
                  {tasks.upcoming_interviews.map((i) => (
                    <li key={i.id}>
                      <Link
                        href={`/interviews/${i.id}`}
                        className="flex items-center gap-3 px-5 py-3 hover:bg-fg/[0.02]"
                      >
                        <span className="grid size-10 place-items-center rounded-xl bg-sky/12 text-sky-700 dark:text-sky">
                          <CalendarClock className="size-5" strokeWidth={1.75} aria-hidden />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-sm font-semibold">
                            {i.job_title}
                          </span>
                          <span className="block text-xs text-muted">
                            {formatDateTime(i.starts_at, locale)}
                          </span>
                        </span>
                        <Badge tone="sky">{t(`kinds.${i.kind}`)}</Badge>
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>
          <Card>
            <CardHeader
              title={t("scorecardsDue")}
              icon={<MessageSquareWarning className="size-5" strokeWidth={1.75} aria-hidden />}
            />
            <CardBody className="p-0">
              {tasks.scorecards_pending.length === 0 ? (
                <EmptyState art="inbox" title={t("noScorecards")} className="py-7" />
              ) : (
                <ul className="divide-y divide-line">
                  {tasks.scorecards_pending.map((s) => (
                    <li key={s.interview_id}>
                      <Link
                        href={`/interviews/${s.interview_id}/scorecard`}
                        className="flex items-center justify-between gap-3 px-5 py-3 hover:bg-fg/[0.02]"
                      >
                        <span className="truncate text-sm font-semibold">{s.job_title}</span>
                        {s.overdue ? (
                          <Badge tone="danger">{t("overdue")}</Badge>
                        ) : (
                          <Badge tone="copper">{t("due")}</Badge>
                        )}
                      </Link>
                    </li>
                  ))}
                </ul>
              )}
            </CardBody>
          </Card>
        </div>
      </div>
    </div>
  );
}

function DashboardSkeleton() {
  return (
    <div className="mx-auto flex max-w-7xl flex-col gap-6">
      <Skeleton className="h-64 w-full rounded-card" />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.6fr_1fr]">
        <Skeleton className="h-96 rounded-card" />
        <Skeleton className="h-96 rounded-card" />
      </div>
    </div>
  );
}

export default function Page() {
  return (
    <Suspense fallback={<DashboardSkeleton />}>
      <Dashboard />
    </Suspense>
  );
}
