import {
  CalendarClock,
  CalendarPlus,
  Check,
  ExternalLink,
  ListChecks,
  MapPin,
  Sparkles,
  Video,
} from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Notice } from "@/components/notice";
import { SubmitButton } from "@/components/submit-button";
import { Link } from "@/i18n/navigation";
import { formatDate, formatDateTime } from "@/lib/format";
import { flash, loadPortal } from "@/lib/portal";
import type { Locale } from "@/lib/types";
import { cancelInterview, requestReview, rescheduleInterview, withdrawApplication } from "./actions";

type Params = Promise<{ locale: string; token: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

export default async function PortalStatusPage({ params, searchParams }: { params: Params; searchParams: Search }) {
  const { locale: raw, token } = await params;
  const locale = raw as Locale;
  setRequestLocale(locale);
  const [loaded, t, query] = await Promise.all([loadPortal(token), getTranslations({ locale }), searchParams]);
  if (!loaded.ok) return null;
  const status = loaded.status;
  const { done, error } = flash(query);
  const portal = { token, locale };
  const outcome = status.outcome;
  return (
    <div className="grid gap-8">
      {done && t.has(`portal.done.${done}`) ? <Notice tone="success">{t(`portal.done.${done}`, { destination: "" })}</Notice> : null}
      {error ? <Notice tone="error">{t.has(`errors.${error}`) ? t(`errors.${error}`) : t("errors.generic")}</Notice> : null}

      <section>
        <p className="text-muted">{t("portal.greeting", { name: status.candidate.first_name })}</p>
        <h1 className="mt-1 text-2xl font-bold tracking-tight sm:text-3xl">{t("portal.appliedFor", { title: status.job.title, org: status.org.name })}</h1>
        <p className="mt-1 text-sm text-muted">{t("portal.appliedOn", { date: formatDate(status.applied_at, locale) })}</p>
      </section>

      <section aria-label={t("portal.title")} className="surface-card p-5 sm:p-6">
        <ol className="grid gap-0 sm:grid-cols-5">
          {status.steps.map((step, index) => {
            const reached = index <= status.step_index;
            const current = index === status.step_index;
            return (
              <li key={step} className="flex items-center gap-3 py-2 sm:flex-col sm:gap-2 sm:py-0 sm:text-center" aria-current={current ? "step" : undefined}>
                <span className={`grid size-9 shrink-0 place-items-center rounded-full border-2 text-sm font-bold ${reached ? "border-brand bg-brand text-brand-ink" : "border-line text-muted"} ${current ? "ring-4 ring-brand/20" : ""}`}>
                  {reached && !current ? <Check className="size-4" aria-hidden /> : index + 1}
                </span>
                <span className={`text-sm ${current ? "font-bold" : reached ? "" : "text-muted"}`}>
                  {t(`portal.steps.${step}`)}
                  {current ? <span className="sr-only"> — {t("portal.stepNow")}</span> : null}
                </span>
              </li>
            );
          })}
        </ol>
        {outcome ? <p className="mt-5 rounded-xl bg-surface-2 p-4 text-center font-medium">{t(`portal.outcome.${outcome}`)}</p> : null}
      </section>

      {status.offer && status.offer.status === "sent" ? (
        <section className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-brand/40 bg-brand/5 p-5">
          <p className="font-bold">{t("portal.offerReady")}</p>
          <Link href={`/p/${token}/offer`} className="btn-brand h-11 px-5">
            {t("portal.viewOffer")}
          </Link>
        </section>
      ) : null}

      {status.interviews.length ? (
        <section aria-labelledby="interviews" className="grid gap-3">
          <h2 id="interviews" className="text-lg font-bold"><CalendarClock aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("portal.interviews")}</h2>
          {status.interviews.map((interview) => (
            <div key={interview.id} className="surface-card grid gap-3 p-5">
              {interview.status === "scheduled" && interview.starts_at ? (
                <p className="font-semibold">{t("portal.interviewScheduled", { when: formatDateTime(interview.starts_at, locale) })}</p>
              ) : (
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <p className="font-semibold">{t("portal.interviewProposed")}</p>
                  <Link href={`/p/${token}/schedule`} className="btn-brand min-h-11 px-4 text-sm">
                    {t("portal.chooseTime")}
                  </Link>
                </div>
              )}
              {interview.status === "scheduled" ? (
                <div className="flex flex-wrap gap-2">
                  {interview.meeting_url ? (
                    <a href={interview.meeting_url} rel="noopener noreferrer" target="_blank" className="inline-flex min-h-11 items-center gap-2 rounded-control border border-line px-3 text-sm hover:bg-surface-2">
                      <Video className="size-4" aria-hidden />
                      {t("portal.joinMeeting")}
                    </a>
                  ) : null}
                  {interview.location?.map_url ? (
                    <a href={interview.location.map_url} rel="noopener noreferrer" target="_blank" className="inline-flex min-h-11 items-center gap-2 rounded-control border border-line px-3 text-sm hover:bg-surface-2">
                      <MapPin className="size-4" aria-hidden />
                      {interview.location.name} · {t("portal.map")}
                    </a>
                  ) : null}
                  <a href={`/api/portal/${token}/interviews/${interview.id}`} className="inline-flex min-h-11 items-center gap-2 rounded-control border border-line px-3 text-sm hover:bg-surface-2">
                    <CalendarPlus className="size-4" aria-hidden />
                    {t("portal.addToCalendar")}
                  </a>
                </div>
              ) : null}
              {interview.status === "scheduled" ? (
                <div className="flex flex-wrap items-center gap-3 border-t border-line pt-3 text-sm">
                  {interview.can_reschedule ? (
                    <form action={rescheduleInterview.bind(null, portal)}>
                      <input type="hidden" name="interview_id" value={interview.id} />
                      <SubmitButton variant="outline" className="min-h-11 px-3 text-sm">{t("portal.reschedule")}</SubmitButton>
                    </form>
                  ) : null}
                  <form action={cancelInterview.bind(null, portal)}>
                    <input type="hidden" name="interview_id" value={interview.id} />
                    <SubmitButton variant="outline" className="min-h-11 px-3 text-sm">{t("portal.cancelInterview")}</SubmitButton>
                  </form>
                  <span className="text-muted">{t("portal.reschedulesLeft", { count: interview.reschedules_left })}</span>
                </div>
              ) : null}
            </div>
          ))}
        </section>
      ) : null}

      <section aria-labelledby="actions" className="grid gap-4">
        <h2 id="actions" className="text-lg font-bold"><ListChecks aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("portal.actions")}</h2>
        {status.review_request ? (
          <Notice tone="info">
            {status.review_request.status === "resolved"
              ? t("portal.reviewDone")
              : t("portal.reviewPending", { date: status.review_request.due_at ? formatDate(status.review_request.due_at, locale) : "—" })}
          </Notice>
        ) : null}
        {status.can_request_review ? (
          <details className="surface-card p-5">
            <summary className="cursor-pointer font-semibold">{t("portal.requestReview")}</summary>
            <p className="mt-2 text-sm text-muted">{t("portal.requestReviewHint")}</p>
            <form action={requestReview.bind(null, portal)} className="mt-4 grid gap-3">
              <label className="grid gap-1 text-sm">
                <span>{t("portal.reviewReason")}</span>
                <textarea name="reason" rows={3} maxLength={2000} className="rounded-control border border-line bg-surface p-3" />
              </label>
              <SubmitButton className="w-fit">{t("portal.requestReview")}</SubmitButton>
            </form>
          </details>
        ) : null}
        {status.can_withdraw ? (
          <details className="surface-card p-5">
            <summary className="cursor-pointer font-semibold">{t("portal.withdraw")}</summary>
            <p className="mt-2 text-sm text-muted">{t("portal.withdrawConfirm")}</p>
            <form action={withdrawApplication.bind(null, portal)} className="mt-4">
              <SubmitButton variant="danger">{t("portal.withdraw")}</SubmitButton>
            </form>
          </details>
        ) : null}
        <Link href={`/p/${token}/privacy`} className="inline-flex items-center gap-2 text-sm text-muted hover:text-fg">
          <ExternalLink className="size-4" aria-hidden />
          {t("portal.privacy")}
        </Link>
      </section>

      <aside className="flex items-start gap-3 rounded-xl border border-line bg-surface-2 p-4 text-sm text-muted">
        <Sparkles className="mt-0.5 size-4 shrink-0 text-violet" aria-hidden />
        <div>
          <strong className="block text-fg">{t("portal.aiNotice")}</strong>
          {status.ai_notice}
        </div>
      </aside>
    </div>
  );
}
