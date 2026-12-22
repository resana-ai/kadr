import { PanelHeader } from "@/components/hiring-scene";
import { Badge, type BadgeTone } from "@resana/ui/badge";
import { buttonClass } from "@resana/ui/button";
import { Avatar, EmptyState, Skeleton } from "@resana/ui/feedback";
import { formatDate, formatNumber, formatTime } from "@resana/ui/jalali";
import { SectionTitle } from "@resana/ui/section-title";
import { CalendarClock, ClipboardPen, Clock, MapPin, Video } from "lucide-react";
import type { Metadata } from "next";
import { connection } from "next/server";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { InterviewActions } from "@/components/interviews/interview-actions";
import { PageHeader } from "@/components/page-header";
import { Link } from "@/i18n/navigation";
import { apiGet } from "@/lib/api/server";
import type { InterviewItem } from "@/lib/types";

type Search = Promise<{ who?: string }>;
type Locale = "fa" | "en";

const STATUS_TONE: Record<string, BadgeTone> = {
  proposed: "copper",
  scheduled: "sky",
  completed: "success",
  cancelled: "neutral",
  no_show: "danger",
};

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "interviews" });
  return { title: t("title") };
}

function jobTitle(item: InterviewItem, locale: Locale): string {
  return locale === "en" ? item.job_title_en || item.job_title : item.job_title;
}

function dayKey(iso: string): string {
  return new Date(iso).toISOString().slice(0, 10);
}

async function Row({ item, locale, scoring }: { item: InterviewItem; locale: Locale; scoring?: boolean }) {
  const t = await getTranslations("interviews");
  const kinds = await getTranslations("dashboard.kinds");
  const names = item.interviewers.map((i) => i.name).join(locale === "fa" ? "، " : ", ");
  return (
    <li className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center">
      <div className="w-28 shrink-0">
        {item.starts_at ? (
          <p className="font-bold tabular-nums">
            {formatTime(item.starts_at, locale)}
            {item.ends_at ? <span className="text-muted"> – {formatTime(item.ends_at, locale)}</span> : null}
          </p>
        ) : (
          <p className="text-sm text-copper-700 dark:text-copper">{t("proposedTitle")}</p>
        )}
        <p className="text-xs text-muted">{kinds.has(item.kind) ? kinds(item.kind) : item.kind}</p>
      </div>
      <div className="min-w-0 flex-1">
        <p className="truncate font-bold">{item.candidate_name}</p>
        <p className="truncate text-sm text-muted">
          {jobTitle(item, locale)}
          {names ? ` · ${t("with", { names })}` : ""}
        </p>
      </div>
      <div className="flex -space-x-2 rtl:space-x-reverse" aria-hidden>
        {item.interviewers.slice(0, 4).map((i) => (
          <Avatar key={i.user_id} name={i.name} size={28} />
        ))}
      </div>
      <Badge tone={STATUS_TONE[item.status] ?? "neutral"}>{t.has(`status.${item.status}`) ? t(`status.${item.status}`) : item.status}</Badge>
      <div className="flex flex-wrap items-center gap-2">
        {item.meeting_url && item.status === "scheduled" && !scoring ? (
          <a href={item.meeting_url} target="_blank" rel="noreferrer noopener" className={buttonClass({ variant: "soft", size: "sm" })}>
            <Video className="size-4" strokeWidth={1.75} aria-hidden />
            {t("join")}
          </a>
        ) : null}
        {item.location?.map_url && !scoring ? (
          <a href={item.location.map_url} target="_blank" rel="noreferrer noopener" className={buttonClass({ variant: "ghost", size: "sm" })}>
            <MapPin className="size-4" strokeWidth={1.75} aria-hidden />
            {t("map")}
          </a>
        ) : null}
        {item.is_interviewer && (scoring || item.my_scorecard_id) ? (
          <Link href={`/interviews/${item.id}/scorecard`} className={buttonClass({ variant: scoring ? "primary" : "outline", size: "sm" })}>
            <ClipboardPen className="size-4" strokeWidth={1.75} aria-hidden />
            {scoring ? t("writeScorecard") : t("viewScorecards")}
          </Link>
        ) : null}
        <Link href={`/jobs/${item.job_id}/pipeline?app=${item.application_id}`} className={buttonClass({ variant: "ghost", size: "sm" })}>
          {t("openApplication")}
        </Link>
        {!scoring ? (
          <InterviewActions interviewId={item.id} candidateName={item.candidate_name} canCancel={Boolean(item.can_cancel)} canMarkNoShow={Boolean(item.can_mark_no_show)} />
        ) : null}
      </div>
    </li>
  );
}

async function Agenda({ searchParams }: { searchParams: Search }) {
  await connection();
  const { who } = await searchParams;
  const mine = who !== "all";
  const locale = (await getLocale()) as Locale;
  const t = await getTranslations("interviews");
  const now = new Date();
  const monthAgo = new Date(now.getTime() - 30 * 86_400_000);
  const [upcoming, recent] = await Promise.all([
    apiGet<{ items: InterviewItem[] }>(`/v1/interviews?mine=${mine}&from=${encodeURIComponent(now.toISOString())}`),
    apiGet<{ items: InterviewItem[] }>(
      `/v1/interviews?mine=${mine}&from=${encodeURIComponent(monthAgo.toISOString())}&to=${encodeURIComponent(now.toISOString())}`,
    ),
  ]);
  const proposed = upcoming.items.filter((i) => !i.starts_at && i.status === "proposed");
  const timed = upcoming.items.filter((i) => i.starts_at && i.status !== "cancelled");
  const toScore = recent.items.filter((i) => i.is_interviewer && !i.my_scorecard_id && i.status !== "cancelled" && i.status !== "no_show");
  const past = recent.items.filter((i) => !toScore.includes(i)).reverse();
  const today = dayKey(now.toISOString());
  const tomorrow = dayKey(new Date(now.getTime() + 86_400_000).toISOString());
  const groups = new Map<string, InterviewItem[]>();
  for (const item of timed) {
    const key = dayKey(item.starts_at as string);
    groups.set(key, [...(groups.get(key) ?? []), item]);
  }
  return (
    <div className="flex flex-col gap-6">
      <section aria-labelledby="to-score" className="surface-card overflow-hidden">
        <h2 id="to-score" className="flex items-center gap-2 border-b border-line px-5 py-4 text-base font-bold">
          <ClipboardPen className="size-4 text-accent" strokeWidth={1.75} aria-hidden />
          {t("toScore")}
          {toScore.length ? <Badge tone="violet">{formatNumber(toScore.length, locale)}</Badge> : null}
        </h2>
        {toScore.length === 0 ? (
          <p className="px-5 py-6 text-sm text-muted">{t("emptyToScore")}</p>
        ) : (
          <ul className="divide-y divide-line">
            {toScore.map((item) => (
              <Row key={item.id} item={item} locale={locale} scoring />
            ))}
          </ul>
        )}
      </section>

      <section aria-labelledby="upcoming" className="flex flex-col gap-3">
        <h2 id="upcoming" className="text-lg font-bold"><CalendarClock aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />
          {t("upcoming")}
        </h2>
        {timed.length === 0 && proposed.length === 0 ? (
          <div className="surface-card">
            <EmptyState art="calendar"
              title={t("emptyUpcoming")}
              description={t("emptyUpcomingHint")}
              action={
                <Link href="/jobs" className={buttonClass({ variant: "outline", size: "sm" })}>
                  {t("openJobs")}
                </Link>
              }
            />
          </div>
        ) : null}
        {[...groups.entries()].map(([day, items]) => (
          <div key={day} className="surface-card overflow-hidden">
            <h3 className="border-b border-line bg-surface-2 px-5 py-2.5 text-sm font-bold">
              {day === today ? t("today") : day === tomorrow ? t("tomorrow") : formatDate(items[0]?.starts_at as string, locale, { weekday: "long" })}
              <span className="ms-2 font-normal text-muted">{formatDate(items[0]?.starts_at as string, locale)}</span>
            </h3>
            <ul className="divide-y divide-line">
              {items.map((item) => (
                <Row key={item.id} item={item} locale={locale} />
              ))}
            </ul>
          </div>
        ))}
        {proposed.length ? (
          <div className="surface-card overflow-hidden">
            <SectionTitle as="h3" className="border-b border-line bg-surface-2 px-5 py-2.5 text-sm font-bold">{t("proposedTitle")}</SectionTitle>
            <ul className="divide-y divide-line">
              {proposed.map((item) => (
                <Row key={item.id} item={item} locale={locale} />
              ))}
            </ul>
          </div>
        ) : null}
      </section>

      <section aria-labelledby="recent" className="flex flex-col gap-3">
        <h2 id="recent" className="text-lg font-bold"><Clock aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />
          {t("recent")}
        </h2>
        {past.length === 0 ? (
          <p className="surface-card px-5 py-6 text-sm text-muted">{t("emptyRecent")}</p>
        ) : (
          <ul className="surface-card divide-y divide-line overflow-hidden">
            {past.map((item) => (
              <Row key={item.id} item={item} locale={locale} />
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

export default async function InterviewsPage({ params, searchParams }: { params: Promise<{ locale: string }>; searchParams: Search }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "interviews" });
  const { who } = await searchParams;
  const all = who === "all";
  return (
    <div className="mx-auto max-w-6xl">
      <PanelHeader compact initial={1} review="interview_kit">
        <PageHeader tile={false}
          title={t("title")}
          description={t("description")}
          actions={
            <nav aria-label={t("title")} className="inline-flex rounded-control border border-line bg-surface p-1 text-sm">
              <Link href="/interviews" aria-current={!all ? "page" : undefined} className={`rounded-[0.4375rem] px-4 py-1.5 ${!all ? "bg-fg text-bg" : "text-muted hover:text-fg"}`}>
                {t("mine")}
              </Link>
              <Link href="/interviews?who=all" aria-current={all ? "page" : undefined} className={`rounded-[0.4375rem] px-4 py-1.5 ${all ? "bg-fg text-bg" : "text-muted hover:text-fg"}`}>
                {t("all")}
              </Link>
            </nav>
          }
        />
      </PanelHeader>
      <Suspense key={who ?? "mine"} fallback={<Skeleton className="h-96 rounded-card" />}>
        <Agenda searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
