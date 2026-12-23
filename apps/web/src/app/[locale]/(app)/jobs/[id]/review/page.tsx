import { Badge, type BadgeTone } from "@resana/ui/badge";
import { buttonClass } from "@resana/ui/button";
import { EmptyState } from "@resana/ui/feedback";
import { SectionTitle } from "@resana/ui/section-title";
import { AlertTriangle, ChevronLeft, ChevronRight, Quote, Search, X } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { BandBadge } from "@/components/chips";
import { ReviewActions } from "@/components/review/review-actions";
import { Link } from "@/i18n/navigation";
import { apiGet } from "@/lib/api/server";
import { reviewFilters, reviewPageSize, reviewPrevious, reviewSorts, type ReviewParams } from "@/lib/review-filters";
import type { Band } from "@/lib/types";

interface QueueItem {
  application_id: string;
  job_id: string;
  display_name: string;
  band: Band | null;
  screening_available: boolean;
  waiting_hours: number;
  knockout_flags: { question_id: string; flag: string; question: string }[] | null;
  top_evidence: { criterion: string | null; verdict: string | null; quote: string | null }[];
  proposal: { draft_id: string; reason_code: string | null; rationale: string | null } | null;
}

const VERDICT: Record<string, BadgeTone> = { met: "success", partial: "sky", not_met: "danger", unknown: "neutral" };

export default async function ReviewPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<ReviewParams> }) {
  const [{ id }, search] = await Promise.all([params, searchParams]);
  const { q, sort: current, start, href, apiQuery } = reviewFilters(id, search);
  const t = await getTranslations("reviewQueue");
  const data = await apiGet<{
    items: QueueItem[];
    total: number;
    next_rows_from: number | null;
    can_review: boolean;
  }>(`/v1/review-queue?${apiQuery}`);
  const previous = reviewPrevious(start, data.total);
  const navigation = (
    <nav aria-label={t("pages")} className="flex flex-wrap items-center justify-between gap-3 text-sm">
      <span role="status" className="text-muted tabular-nums">
        {data.items.length > 0
          ? t("range", { start, end: start + data.items.length - 1, total: data.total })
          : t("remaining", { total: data.total })}
      </span>
      <div className="flex flex-wrap gap-2">
        {start > reviewPageSize + 1 ? (
          <Link href={href()} className={buttonClass({ variant: "ghost", className: "min-h-11" })}>{t("first")}</Link>
        ) : null}
        {previous ? (
          <Link href={href({ start: previous })} rel="prev" className={buttonClass({ variant: "outline", className: "min-h-11" })}>
            <ChevronLeft aria-hidden className="size-4 rtl:rotate-180" /> {t("previous")}
          </Link>
        ) : null}
        {data.next_rows_from ? (
          <Link href={href({ start: data.next_rows_from })} rel="next" className={buttonClass({ variant: "outline", className: "min-h-11" })}>
            {t("next")} <ChevronRight aria-hidden className="size-4 rtl:rotate-180" />
          </Link>
        ) : null}
      </div>
    </nav>
  );
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <SectionTitle className="text-xl font-bold">{t("title")}</SectionTitle>
          <p className="mt-1 max-w-2xl text-sm text-muted">{t("description")}</p>
        </div>
        <nav aria-label={t("sort")} className="inline-flex max-w-full flex-wrap rounded-control border border-line bg-surface p-1 text-sm">
          {reviewSorts.map((s) => (
            <Link
              key={s}
              href={href({ sort: s })}
              aria-current={current === s ? "page" : undefined}
              className={`inline-flex min-h-11 items-center rounded-[0.4375rem] px-3 py-1.5 ${current === s ? "bg-fg text-bg" : "text-muted hover:text-fg"}`}
            >
              {t(`sorts.${s}`)}
            </Link>
          ))}
        </nav>
      </div>
      <form key={q} role="search" method="get" className="flex flex-wrap items-end gap-2">
        <input type="hidden" name="sort" value={current} />
        <label className="flex min-w-0 flex-[1_1_15rem] flex-col gap-1.5 text-sm">
          {t("query")}
          <input type="search" name="q" dir="auto" maxLength={100} defaultValue={q} autoComplete="off"
            className="min-h-11 w-full rounded-control border border-line bg-surface px-3 text-base" />
        </label>
        <button type="submit" className={buttonClass({ variant: "outline", className: "min-h-11" })}>
          <Search aria-hidden className="size-4" /> {t("search")}
        </button>
        {q ? (
          <Link href={href({ clear: true })} className={buttonClass({ variant: "ghost", className: "min-h-11" })}>
            <X aria-hidden className="size-4" />{t("clear")}
          </Link>
        ) : null}
      </form>
      {navigation}
      {data.items.length === 0 ? (
        <div className="surface-card">
          <EmptyState art="inbox" title={data.total ? t("pageCleared") : q ? t("noMatch") : t("empty")} />
        </div>
      ) : (
        <ul className="flex flex-col gap-4">
          {data.items.map((item) => (
            <li key={item.application_id} className="surface-card flex flex-col gap-4 p-5">
              <div className="flex flex-wrap items-center gap-3">
                <span className="text-lg font-bold">{item.display_name}</span>
                <BandBadge band={item.band} />
                <span className="text-sm text-muted">{t("waiting", { hours: item.waiting_hours })}</span>
                <Link href={`/jobs/${item.job_id}/pipeline?app=${item.application_id}`} className={buttonClass({ variant: "ghost", size: "sm", className: "ms-auto" })}>
                  {t("open")}
                </Link>
              </div>
              {item.knockout_flags?.length ? (
                <p className="flex items-center gap-2 rounded-xl bg-copper/10 px-3 py-2 text-sm text-copper-700 dark:text-copper">
                  <AlertTriangle className="size-4 shrink-0" aria-hidden />
                  {t("knockouts")}: {item.knockout_flags.map((k) => k.question).filter(Boolean).join(" · ")}
                </p>
              ) : null}
              <section aria-label={t("evidence")}>
                {item.top_evidence.length === 0 ? (
                  <p className="text-sm text-muted">{t("noEvidence")}</p>
                ) : (
                  <ul className="grid gap-2 md:grid-cols-3">
                    {item.top_evidence.map((e, i) => (
                      <li key={i} className="flex flex-col gap-2 rounded-xl border border-line p-3 text-sm">
                        <span className="flex items-start justify-between gap-2">
                          <span className="font-medium">{e.criterion}</span>
                          {e.verdict ? <Badge tone={VERDICT[e.verdict] ?? "neutral"}>{t.has(`verdict.${e.verdict}`) ? t(`verdict.${e.verdict}`) : e.verdict}</Badge> : null}
                        </span>
                        {e.quote ? (
                          <blockquote className="flex gap-1.5 text-muted" dir="auto">
                            <Quote className="mt-0.5 size-3.5 shrink-0" aria-hidden />
                            {e.quote}
                          </blockquote>
                        ) : null}
                      </li>
                    ))}
                  </ul>
                )}
              </section>
              {item.proposal ? (
                <p className="rounded-xl bg-red-copper/10 px-3 py-2 text-sm text-danger-700 dark:text-red-copper">
                  {t("proposal")}
                  {item.proposal.rationale ? `: ${item.proposal.rationale}` : ""}
                </p>
              ) : null}
              {data.can_review && item.screening_available ? (
                <ReviewActions applicationId={item.application_id} band={item.band} />
              ) : !item.screening_available ? (
                <p className="text-sm text-muted">{t("notScored")}</p>
              ) : null}
            </li>
          ))}
        </ul>
      )}
      {data.items.length > 3 && data.total > reviewPageSize ? navigation : null}
    </div>
  );
}
