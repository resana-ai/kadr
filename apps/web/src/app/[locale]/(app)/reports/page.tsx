import { SectionTitle } from "@resana/ui/section-title";
import { PanelHeader } from "@/components/hiring-scene";
import { connection } from "next/server";
import { Badge } from "@resana/ui/badge";
import { buttonClass } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { BarList, Funnel } from "@resana/ui/charts";
import { EmptyState, Ledger, LedgerCell, LedgerFigure, Skeleton } from "@resana/ui/feedback";
import { formatDateTime, formatNumber, formatToman } from "@resana/ui/jalali";
import { BriefcaseBusiness, Clock, Eye, FileSignature, Filter, Radio, Scale, UserRoundCheck, Users } from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { JobPicker } from "@/components/job-picker";
import { PageExplain } from "@/components/page-ai";
import { PageHeader } from "@/components/page-header";
import { Link } from "@/i18n/navigation";
import { apiGet, apiTry } from "@/lib/api/server";
import type { Me } from "@/lib/types";

type Search = Promise<{ days?: string; job?: string }>;
type Locale = "fa" | "en";

const PERIODS = [30, 90, 180, 365] as const;

interface FunnelReport {
  funnel: { stage_category: string; count: number; conversion: number | null }[];
  total: number;
  rejected: number;
  withdrawn: number;
  data_as_of: string;
}
interface SpeedReport {
  hires: number;
  time_to_hire_median_days: number | null;
  time_to_fill_median_days: number | null;
  time_to_first_review_median_hours: number | null;
  median_days_in_stage: Record<string, number>;
}
interface SourceRow {
  channel: string;
  label: string;
  views: number;
  clicks: number;
  applies: number;
  interviews: number;
  hires: number;
  unknown_stats: boolean;
  cost_per_hire: { amount: number } | null;
}
interface TeamReport {
  interviews: number;
  scorecards_submitted: number;
  scorecards_expected: number;
  scorecards_on_time_rate: number | null;
  no_show_rate: number | null;
}
interface OffersReport {
  sent: number;
  accepted: number;
  acceptance_rate: number | null;
  median_response_hours: number | null;
  decline_reasons: Record<string, number>;
}
interface JobRow {
  job_id: string;
  title: string;
  title_en: string | null;
  status: string;
  applications: number;
  awaiting_review: number;
  interviewing: number;
  offers: number;
  hires: number;
  first_review_median_hours: number | null;
  days_open: number | null;
}
interface FairnessReport {
  min_group_size: number;
  responses: number;
  dimensions: {
    dimension: string;
    stages: { from: string; to: string; groups: { group: string; entered: number; passed: number | null; rate: number | null; impact_ratio: number | null; hidden: boolean; alert: boolean }[] }[];
  }[];
}

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "reports" });
  return { title: t("title") };
}

function daysAgo(days: number): string {
  return new Date(Date.now() - days * 86_400_000).toISOString();
}

function percent(value: number | null, locale: Locale): string {
  return value == null ? "—" : `${formatNumber(Math.round(value * 100), locale)}${locale === "fa" ? "٪" : "%"}`;
}

async function ByJob({ rows, days, locale }: { rows: JobRow[]; days: number; locale: Locale }) {
  const t = await getTranslations("reports.byJob");
  const most = Math.max(...rows.map((r) => r.applications), 1);
  const head = "px-4 py-3 text-end font-medium";
  return (
    <Card>
      <CardHeader title={t("title")} description={t("description")} icon={<BriefcaseBusiness className="size-4" strokeWidth={1.75} />} />
      <div className="overflow-x-auto" role="region" aria-label={t("title")} tabIndex={0}>
        <table className="w-full min-w-[46rem] text-sm">
          <caption className="sr-only">{t("title")}</caption>
          <thead className="border-y border-line bg-surface-2 text-xs text-muted">
            <tr>
              <th scope="col" className="px-4 py-3 text-start font-medium">
                {t("job")}
              </th>
              <th scope="col" className={head}>
                {t("applications")}
              </th>
              <th scope="col" className={head}>
                {t("awaitingReview")}
              </th>
              <th scope="col" className={head}>
                {t("interviewing")}
              </th>
              <th scope="col" className={head}>
                {t("offers")}
              </th>
              <th scope="col" className={head}>
                {t("hires")}
              </th>
              <th scope="col" className={head}>
                {t("firstReview")}
              </th>
              <th scope="col" className={head}>
                {t("daysOpen")}
              </th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map((row) => {
              const title = locale === "en" ? row.title_en || row.title : row.title;
              return (
                <tr key={row.job_id} className="hover:bg-surface-2/60">
                  <td className="px-4 py-3">
                    <Link href={`/reports?job=${row.job_id}&days=${days}`} className="font-semibold hover:underline">
                      {title}
                    </Link>
                    <div className="mt-1.5 h-1.5 w-full max-w-48 overflow-hidden rounded-full bg-surface-2" aria-hidden>
                      <div className="h-full rounded-full bg-flow" style={{ width: `${Math.max((row.applications / most) * 100, row.applications ? 4 : 0)}%` }} />
                    </div>
                  </td>
                  <td className="px-4 py-3 text-end font-bold tabular-nums">{formatNumber(row.applications, locale)}</td>
                  <td className="px-4 py-3 text-end tabular-nums">
                    {row.awaiting_review ? <Badge tone="violet">{formatNumber(row.awaiting_review, locale)}</Badge> : <span className="text-muted">{formatNumber(0, locale)}</span>}
                  </td>
                  <td className="px-4 py-3 text-end tabular-nums">{formatNumber(row.interviewing, locale)}</td>
                  <td className="px-4 py-3 text-end tabular-nums">{formatNumber(row.offers, locale)}</td>
                  <td className="px-4 py-3 text-end tabular-nums">{row.hires ? <Badge tone="success">{formatNumber(row.hires, locale)}</Badge> : formatNumber(0, locale)}</td>
                  <td className="px-4 py-3 text-end tabular-nums">
                    {row.first_review_median_hours == null ? <span className="text-muted">—</span> : t("hours", { value: formatNumber(row.first_review_median_hours, locale) })}
                  </td>
                  <td className="px-4 py-3 text-end tabular-nums">{row.days_open == null ? <span className="text-muted">—</span> : formatNumber(row.days_open, locale)}</td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </Card>
  );
}

async function Report({ searchParams }: { searchParams: Search }) {
  await connection();
  const sp = await searchParams;
  const locale = (await getLocale()) as Locale;
  const t = await getTranslations("reports");
  const cats = await getTranslations("stageCategory");
  const days = PERIODS.includes(Number(sp.days) as (typeof PERIODS)[number]) ? Number(sp.days) : 90;
  const query = new URLSearchParams({ from: daysAgo(days) });
  if (sp.job && /^job_[0-9A-Z]+$/.test(sp.job)) query.set("job_id", sp.job);
  const q = query.toString();
  const [funnel, speed, sources, team, offers, me] = await Promise.all([
    apiGet<FunnelReport>(`/v1/reports/funnel?${q}`),
    apiGet<SpeedReport>(`/v1/reports/time-to-hire?${q}`),
    apiGet<{ sources: SourceRow[] }>(`/v1/reports/sources?${q}`),
    apiGet<TeamReport>(`/v1/reports/team-activity?${q}`),
    apiGet<OffersReport>(`/v1/reports/offers?${q}`),
    apiGet<Me>("/v1/me"),
  ]);
  const fairness = (me.capabilities["reports.fairness"] ?? "none") !== "none" ? await apiTry<FairnessReport>(`/v1/reports/fairness?${q}`) : null;
  const byJob = query.has("job_id") ? null : await apiTry<{ items: JobRow[] }>(`/v1/reports/jobs?${q}`);
  const kpis = [
    { key: "applications", icon: Users, value: formatNumber(funnel.total, locale) },
    { key: "hires", icon: UserRoundCheck, value: formatNumber(speed.hires, locale) },
    { key: "timeToHire", icon: Clock, value: speed.time_to_hire_median_days == null ? "—" : t("kpi.daysValue", { value: formatNumber(speed.time_to_hire_median_days, locale) }) },
    { key: "firstReview", icon: Eye, value: speed.time_to_first_review_median_hours == null ? "—" : t("kpi.hoursValue", { value: formatNumber(speed.time_to_first_review_median_hours, locale) }) },
    { key: "acceptance", icon: FileSignature, value: percent(offers.acceptance_rate, locale) },
  ];
  const stageSpeed = Object.entries(speed.median_days_in_stage ?? {}).map(([cat, value]) => ({ label: cats.has(cat) ? cats(cat) : cat, value: Math.round(value * 10) / 10 }));
  const declines = Object.entries(offers.decline_reasons).map(([reason, value]) => ({ label: reason.replace(/_/g, " "), value }));
  return (
    <div className="flex flex-col gap-6">
      <PageExplain
        locale={locale}
        surface="reports"
        title={t("title")}
        instruction="Explain these hiring reports for a talent lead: the funnel, the speed, the sources and the offers. Say what stands out and what to look at next. Counts only."
        context={{
          period_days: days,
          applications: funnel.total,
          funnel,
          hires: speed.hires,
          median_days_to_hire: speed.time_to_hire_median_days,
          median_hours_to_first_review: speed.time_to_first_review_median_hours,
          median_days_in_stage: speed.median_days_in_stage ?? {},
          offer_acceptance_rate: offers.acceptance_rate,
          offer_decline_reasons: offers.decline_reasons,
          sources: sources.sources.slice(0, 10),
        }}
      />
      <Ledger columns={5}>
        {kpis.map(({ key, icon: Icon, value }) => (
          <LedgerCell key={key}>
            <LedgerFigure
              label={t(`kpi.${key}`)}
              value={value}
              hint={value === "—" ? t("kpi.notYet") : undefined}
              icon={<Icon strokeWidth={1.75} aria-hidden />}
              dim={value === "—"}
            />
          </LedgerCell>
        ))}
      </Ledger>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title={t("funnel")} icon={<Filter className="size-4" strokeWidth={1.75} />} />
          <CardBody className="px-3 sm:px-5">
            <Funnel locale={locale} label={t("funnelLabel")} steps={funnel.funnel.map((s) => ({ label: cats.has(s.stage_category) ? cats(s.stage_category) : s.stage_category, count: s.count, conversion: s.conversion }))} />
          </CardBody>
        </Card>
        <Card>
          <CardHeader title={t("speed")} icon={<Clock className="size-4" strokeWidth={1.75} />} />
          <CardBody>
            {stageSpeed.length ? (
              <BarList data={stageSpeed} locale={locale} />
            ) : (
              <EmptyState art="chart" title={t("speedEmpty")} description={t("speedEmptyHint")} className="px-0 py-8 sm:px-6" />
            )}
          </CardBody>
        </Card>
      </div>

      {byJob && byJob.items.length ? <ByJob rows={byJob.items} days={days} locale={locale} /> : null}

      <Card>
        <CardHeader title={t("sources")} icon={<Radio className="size-4" strokeWidth={1.75} />} />
        {sources.sources.length === 0 ? (
          <CardBody className="text-sm text-muted">{t("noSources")}</CardBody>
        ) : (
          <div className="overflow-x-auto" role="region" aria-label={t("sources")} tabIndex={0}>
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-line bg-surface-2">
                  {["source", "views", "clicks", "applies", "interviews", "hiresCol", "costPerHire"].map((col) => (
                    <th key={col} scope="col" className={`px-4 py-3 font-medium text-muted ${col === "source" ? "text-start" : "text-end"}`}>
                      {t(col)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {sources.sources.map((row) => (
                  <tr key={row.channel}>
                    <th scope="row" className="px-4 py-3 text-start font-medium">
                      {t.has(`sourceNames.${row.channel}`) ? t(`sourceNames.${row.channel}`) : row.label}
                    </th>
                    <td className="px-4 py-3 text-end tabular-nums">{row.unknown_stats ? "—" : formatNumber(row.views, locale)}</td>
                    <td className="px-4 py-3 text-end tabular-nums">{row.unknown_stats ? "—" : formatNumber(row.clicks, locale)}</td>
                    <td className="px-4 py-3 text-end font-bold tabular-nums">{formatNumber(row.applies, locale)}</td>
                    <td className="px-4 py-3 text-end tabular-nums">{formatNumber(row.interviews, locale)}</td>
                    <td className="px-4 py-3 text-end tabular-nums">{formatNumber(row.hires, locale)}</td>
                    <td className="px-4 py-3 text-end tabular-nums">{row.cost_per_hire ? formatToman(row.cost_per_hire.amount, locale) : "—"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title={t("team")} icon={<Users className="size-4" strokeWidth={1.75} />} />
          <CardBody className="grid grid-cols-2 gap-4">
            <div>
              <p className="text-xs font-medium text-muted">{t("scorecardsOnTime")}</p>
              <p className="mt-1 text-2xl font-bold tabular-nums">{percent(team.scorecards_on_time_rate, locale)}</p>
              <p className="mt-1 text-xs text-muted">{t("scorecardCount", { submitted: team.scorecards_submitted, expected: team.scorecards_expected })}</p>
            </div>
            <div>
              <p className="text-xs font-medium text-muted">{t("noShowRate")}</p>
              <p className="mt-1 text-2xl font-bold tabular-nums">{percent(team.no_show_rate, locale)}</p>
            </div>
          </CardBody>
        </Card>
        <Card>
          <CardHeader title={t("offers")} description={t("offersSent", { sent: offers.sent, accepted: offers.accepted })} icon={<FileSignature className="size-4" strokeWidth={1.75} />} />
          <CardBody className="flex flex-col gap-4">
            <div>
              <p className="text-xs font-medium text-muted">{t("responseTime")}</p>
              <p className="mt-1 text-lg font-bold">{offers.median_response_hours == null ? "—" : t("kpi.hoursValue", { value: formatNumber(offers.median_response_hours, locale) })}</p>
            </div>
            <div>
              <p className="mb-2 text-xs font-medium text-muted">{t("declineReasons")}</p>
              {declines.length ? <BarList data={declines} locale={locale} /> : <p className="text-sm text-muted">{t("noDeclines")}</p>}
            </div>
          </CardBody>
        </Card>
      </div>

      {fairness ? (
        <Card>
          <CardHeader title={t("fairness")} description={t("fairnessHint", { min: fairness.min_group_size })} icon={<Scale className="size-4" strokeWidth={1.75} />} />
          <CardBody className="flex flex-col gap-6">
            {fairness.dimensions.every((d) => d.stages.length === 0) ? (
              <p className="text-sm text-muted">{t("noFairness", { responses: fairness.responses })}</p>
            ) : (
              fairness.dimensions
                .filter((d) => d.stages.length)
                .map((d) => (
                  <section key={d.dimension} aria-label={t(`dimension.${d.dimension}`)}>
                    <SectionTitle as="h3" className="mb-3 font-bold" icon={<Users aria-hidden />}>{t(`dimension.${d.dimension}`)}</SectionTitle>
                    {d.stages.map((stage) => (
                      <div key={`${stage.from}-${stage.to}`} className="mb-4 overflow-x-auto rounded-xl border border-line" role="region" aria-label={t(`dimension.${d.dimension}`)} tabIndex={0}>
                        <p className="border-b border-line bg-surface-2 px-4 py-2 text-sm font-medium">
                          {cats.has(stage.from) ? cats(stage.from) : stage.from} → {cats.has(stage.to) ? cats(stage.to) : stage.to}
                        </p>
                        <table className="w-full text-sm">
                          <thead>
                            <tr>
                              {["group", "entered", "passed", "rate", "impact"].map((col) => (
                                <th key={col} scope="col" className={`px-4 py-2 font-medium text-muted ${col === "group" ? "text-start" : "text-end"}`}>
                                  {t(col)}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-line">
                            {stage.groups.map((g) => (
                              <tr key={g.group}>
                                <th scope="row" className="px-4 py-2 text-start font-medium">
                                  {g.group}
                                  {g.alert ? <Badge tone="danger" className="ms-2">{t("alert")}</Badge> : null}
                                </th>
                                {g.hidden ? (
                                  <td colSpan={4} className="px-4 py-2 text-end text-muted">
                                    {t("hiddenGroup")}
                                  </td>
                                ) : (
                                  <>
                                    <td className="px-4 py-2 text-end tabular-nums">{formatNumber(g.entered, locale)}</td>
                                    <td className="px-4 py-2 text-end tabular-nums">{g.passed == null ? "—" : formatNumber(g.passed, locale)}</td>
                                    <td className="px-4 py-2 text-end tabular-nums">{percent(g.rate, locale)}</td>
                                    <td className={`px-4 py-2 text-end font-bold tabular-nums ${g.alert ? "text-danger-700 dark:text-red-copper" : ""}`}>
                                      {g.impact_ratio == null ? "—" : formatNumber(Math.round(g.impact_ratio * 100) / 100, locale)}
                                    </td>
                                  </>
                                )}
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ))}
                  </section>
                ))
            )}
          </CardBody>
        </Card>
      ) : null}
      <p className="text-xs text-muted">{t("dataAsOf", { when: formatDateTime(funnel.data_as_of, locale) })}</p>
    </div>
  );
}

export default async function ReportsPage({ params, searchParams }: { params: Promise<{ locale: string }>; searchParams: Search }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "reports" });
  const sp = await searchParams;
  const days = PERIODS.includes(Number(sp.days) as (typeof PERIODS)[number]) ? Number(sp.days) : 90;
  const chosen = sp.job && /^job_[0-9A-Z]+$/.test(sp.job) ? await apiTry<{ id: string; title: string; title_en: string | null }>(`/v1/jobs/${sp.job}`) : null;
  return (
    <div className="mx-auto max-w-7xl">
      <PanelHeader compact initial={1} review="pipeline_insights">
        <PageHeader
          tile={false}
          title={t("title")}
          description={t("description")}
          actions={
            <Link href="/reports/builder" className={buttonClass({ variant: "outline" })}>
              {t("builder")}
            </Link>
          }
        />
      </PanelHeader>
      <form action="" className="surface-card mb-6 flex flex-wrap items-end gap-3 p-4">
        <fieldset className="flex w-full min-w-0 flex-col gap-1.5 sm:w-auto">
          <legend className="mb-1.5 text-xs font-medium text-muted">{t("period")}</legend>
          <div className="grid grid-cols-2 rounded-control border border-line bg-surface p-1 text-sm sm:grid-cols-4">
            {PERIODS.map((p) => (
              <label key={p} className={`flex min-h-11 min-w-0 cursor-pointer items-center justify-center rounded-[0.4375rem] px-3 py-1.5 text-center has-[:checked]:bg-fg has-[:checked]:text-bg has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-1 has-[:focus-visible]:outline-fg ${days === p ? "" : "text-muted"}`}>
                <input type="radio" name="days" value={p} defaultChecked={days === p} className="sr-only" />
                {t("days", { count: p })}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="flex min-w-[min(100%,14rem)] flex-1 flex-col gap-1.5 text-xs font-medium text-muted">
          <label htmlFor="report-job">
            {t("job")}
          </label>
          <JobPicker
            id="report-job"
            name="job"
            label={t("job")}
            placeholder={t("allJobs")}
            status="all"
            selected={chosen ? { id: chosen.id, label: locale === "fa" ? chosen.title : chosen.title_en || chosen.title } : null}
          />
        </div>
        <button type="submit" className={buttonClass({ variant: "solid" })}>
          {t("apply")}
        </button>
        {sp.job || sp.days ? (
          <Link href="/reports" className={buttonClass({ variant: "ghost" })}>
            {t("reset")}
          </Link>
        ) : null}
      </form>
      <Suspense key={`${days}-${sp.job ?? ""}`} fallback={<Skeleton className="h-[40rem] rounded-card" />}>
        <Report searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
