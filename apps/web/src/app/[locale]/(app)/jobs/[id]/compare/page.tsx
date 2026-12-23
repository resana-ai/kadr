import { Badge, type BadgeTone } from "@resana/ui/badge";
import { cn } from "@resana/ui/cn";
import { EmptyState } from "@resana/ui/feedback";
import { formatNumber } from "@resana/ui/jalali";
import { SectionTitle } from "@resana/ui/section-title";
import { AlertTriangle, Check, CircleDashed, Minus, X } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { BandBadge } from "@/components/chips";
import { ComparePicker, type Pick } from "@/components/review/compare-picker";
import { Link } from "@/i18n/navigation";
import { apiGet, apiGetAll } from "@/lib/api/server";
import { stageName } from "@/lib/format";
import type { Band } from "@/lib/types";

type Verdict = "met" | "partial" | "not_met" | "unknown";

interface Criterion {
  id: string;
  text: string;
  kind: "must" | "nice";
  weight: number;
}

interface Column {
  application_id: string;
  display_name: string;
  anonymous: boolean;
  status: string;
  stage: { id: string; name: string; name_en?: string | null; category: string } | null;
  band: Band | null;
  screening_status: string;
  needs_review: boolean;
  knockout_flags: number;
  source: { type: string; channel: string | null };
  applied_at: string;
  days_in_pipeline: number;
  days_in_stage: number;
  met: { must: number; nice: number };
  verdicts: Record<string, { verdict: Verdict; quote: string | null }>;
  panel: { interviews: number; scorecards: number; expected: number; recommendations: Record<string, number> } | null;
}

interface Comparison {
  job: { id: string; title: string };
  criteria: Criterion[];
  totals: { must: number; nice: number };
  candidates: Column[];
  max: number;
}

const TONE: Record<Verdict, BadgeTone> = { met: "success", partial: "sky", not_met: "danger", unknown: "neutral" };
const ICON = { met: Check, partial: CircleDashed, not_met: X, unknown: Minus } as const;
const RECOMMENDATION: Record<string, BadgeTone> = { strong_yes: "success", yes: "success", no: "copper", strong_no: "danger" };
const MAX = 4;

function Meter({ value, total, label }: { value: number; total: number; label: string }) {
  return (
    <div className="flex flex-col gap-1.5">
      <span className="text-sm font-semibold">{label}</span>
      <span className="flex gap-1" aria-hidden>
        {Array.from({ length: total }, (_, i) => (
          <span key={i} className={cn("h-1.5 flex-1 rounded-full", i < value ? "bg-success" : "bg-line")} />
        ))}
      </span>
    </div>
  );
}

export default async function ComparePage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ ids?: string }> }) {
  const [{ id }, { ids }] = await Promise.all([params, searchParams]);
  const [t, sources, locale] = await Promise.all([getTranslations("compare"), getTranslations("pipeline.sources"), getLocale()]);
  const lang = locale as "fa" | "en";
  const chosen = [...new Set((ids ?? "").split(",").map((x) => x.trim()).filter(Boolean))].slice(0, MAX);
  const cards = await apiGetAll<Pick>(`/v1/jobs/${encodeURIComponent(id)}/applications?status=active&limit=100`, 3);
  const picks = cards.map((c) => ({ id: c.id, display_name: c.display_name, band: c.band, stage_id: c.stage_id, headline: c.headline ?? null }));
  let data: Comparison | null = null;
  let stale = false;
  if (chosen.length >= 2) {
    try {
      data = await apiGet<Comparison>(`/v1/jobs/${encodeURIComponent(id)}/compare?ids=${chosen.map(encodeURIComponent).join(",")}`, { allow404: true });
    } catch {
      stale = true;
    }
  }
  const intro = (
    <div>
      <SectionTitle className="text-xl font-bold">{t("title")}</SectionTitle>
      <p className="mt-1 max-w-2xl text-sm text-muted">{t("description")}</p>
    </div>
  );
  if (!data) {
    return (
      <div className="flex flex-col gap-5">
        {intro}
        {stale ? (
          <p className="flex items-center gap-2 rounded-xl bg-copper/10 px-3 py-2 text-sm text-copper-700 dark:text-copper">
            <AlertTriangle className="size-4 shrink-0" aria-hidden />
            {t("stale")}
          </p>
        ) : null}
        {picks.length < 2 ? (
          <div className="surface-card">
            <EmptyState art="people" title={t("empty")} description={t("emptyHint")} />
          </div>
        ) : (
          <ComparePicker jobId={id} picks={picks} initial={chosen} max={MAX} />
        )}
      </div>
    );
  }
  const best = Math.max(...data.candidates.map((c) => c.met.must));
  const leaders = data.candidates.filter((c) => c.met.must === best);
  const groups = (["must", "nice"] as const).map((kind) => ({ kind, items: data.criteria.filter((c) => c.kind === kind) })).filter((g) => g.items.length);
  const without = (applicationId: string) => {
    const rest = data.candidates.map((c) => c.application_id).filter((x) => x !== applicationId);
    return rest.length ? `/jobs/${id}/compare?ids=${rest.join(",")}` : `/jobs/${id}/compare`;
  };
  const showPanel = data.candidates.some((c) => c.panel);
  return (
    <div className="flex flex-col gap-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        {intro}
        <ComparePicker jobId={id} picks={picks} initial={data.candidates.map((c) => c.application_id)} max={MAX} compact />
      </div>
      {data.criteria.length === 0 ? (
        <p className="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-xl bg-copper/10 px-4 py-3 text-sm text-copper-700 dark:text-copper">
          <AlertTriangle className="size-4 shrink-0" aria-hidden />
          {t("noCriteria")}
          <Link href={`/jobs/${id}/edit`} className="font-semibold underline underline-offset-4">
            {t("addCriteria")}
          </Link>
        </p>
      ) : null}
      <div className="surface-card overflow-x-auto">
        <table className="w-full min-w-[44rem] border-separate border-spacing-0 text-sm">
          <caption className="sr-only">{t("caption", { job: data.job.title })}</caption>
          <thead>
            <tr>
              <th scope="col" className="sticky start-0 z-10 w-64 min-w-52 bg-surface p-4 text-start align-bottom text-xs font-semibold uppercase tracking-wide text-muted">
                {t("criterion")}
              </th>
              {data.candidates.map((c) => (
                <th key={c.application_id} scope="col" className="min-w-56 border-s border-line p-4 text-start align-top font-normal">
                  <div className="flex items-start justify-between gap-2">
                    <Link href={`/jobs/${id}/pipeline?app=${c.application_id}`} className="text-base font-bold hover:underline">
                      {c.display_name}
                    </Link>
                    <Link href={without(c.application_id)} aria-label={t("remove", { name: c.display_name })} className="rounded-md p-1 text-muted hover:bg-surface-2 hover:text-fg">
                      <X className="size-4" aria-hidden />
                    </Link>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-1.5">
                    {c.stage ? <Badge tone="neutral">{stageName(c.stage, locale)}</Badge> : null}
                    <BandBadge band={c.band} status={c.screening_status} />
                    {leaders.length === 1 && leaders[0]?.application_id === c.application_id && best > 0 ? <Badge tone="violet">{t("mostMust")}</Badge> : null}
                  </div>
                  <p className="mt-2 text-xs text-muted">
                    {t("inPipeline", { days: formatNumber(c.days_in_pipeline, lang) })}
                    {c.source.type ? ` · ${sources.has(c.source.type) ? sources(c.source.type) : c.source.type}` : ""}
                  </p>
                </th>
              ))}
            </tr>
            <tr className={data.criteria.length ? "" : "hidden"}>
              <th scope="row" className="sticky start-0 z-10 bg-surface p-4 text-start font-semibold">
                {t("summary")}
              </th>
              {data.candidates.map((c) => (
                <td key={c.application_id} className="border-s border-line p-4 align-top">
                  <div className="flex flex-col gap-3">
                    {data.totals.must ? (
                      <Meter value={c.met.must} total={data.totals.must} label={t("mustMet", { met: formatNumber(c.met.must, lang), total: formatNumber(data.totals.must, lang) })} />
                    ) : null}
                    {data.totals.nice ? (
                      <Meter value={c.met.nice} total={data.totals.nice} label={t("niceMet", { met: formatNumber(c.met.nice, lang), total: formatNumber(data.totals.nice, lang) })} />
                    ) : null}
                    {c.knockout_flags ? (
                      <span className="inline-flex items-center gap-1.5 text-xs text-copper-700 dark:text-copper">
                        <AlertTriangle className="size-3.5" aria-hidden />
                        {t("knockouts", { count: formatNumber(c.knockout_flags, lang) })}
                      </span>
                    ) : null}
                  </div>
                </td>
              ))}
            </tr>
          </thead>
          {groups.map((group) => (
            <tbody key={group.kind}>
              <tr>
                <th scope="colgroup" colSpan={data.candidates.length + 1} className="sticky start-0 border-t border-line bg-surface-2 px-4 py-2 text-start text-xs font-semibold uppercase tracking-wide text-muted">
                  {t(`kinds.${group.kind}`)}
                </th>
              </tr>
              {group.items.map((criterion) => (
                <tr key={criterion.id}>
                  <th scope="row" dir="auto" className="sticky start-0 z-10 border-t border-line bg-surface p-4 text-start align-top font-medium leading-6">
                    {criterion.text}
                  </th>
                  {data.candidates.map((c) => {
                    const cell = c.verdicts[criterion.id] ?? { verdict: "unknown" as Verdict, quote: null };
                    const Icon = ICON[cell.verdict];
                    return (
                      <td key={c.application_id} className="border-s border-t border-line p-4 align-top">
                        <Badge tone={TONE[cell.verdict]}>
                          <Icon className="size-3.5" aria-hidden />
                          {t(`verdicts.${cell.verdict}`)}
                        </Badge>
                        {cell.quote ? (
                          <blockquote className="mt-2 line-clamp-4 border-s-2 border-line ps-2 text-xs leading-5 text-muted" title={cell.quote} dir="auto">
                            {cell.quote}
                          </blockquote>
                        ) : null}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          ))}
          {showPanel ? (
            <tbody>
              <tr>
                <th scope="colgroup" colSpan={data.candidates.length + 1} className="sticky start-0 border-t border-line bg-surface-2 px-4 py-2 text-start text-xs font-semibold uppercase tracking-wide text-muted">
                  {t("interviews")}
                </th>
              </tr>
              <tr>
                <th scope="row" className="sticky start-0 z-10 border-t border-line bg-surface p-4 text-start align-top font-medium">
                  {t("panel")}
                </th>
                {data.candidates.map((c) => (
                  <td key={c.application_id} className="border-s border-t border-line p-4 align-top">
                    {c.panel && c.panel.interviews ? (
                      <div className="flex flex-col gap-2">
                        <span className="text-xs text-muted">
                          {t("scorecards", { done: formatNumber(c.panel.scorecards, lang), expected: formatNumber(c.panel.expected, lang) })}
                        </span>
                        <span className="flex flex-wrap gap-1.5">
                          {Object.entries(c.panel.recommendations)
                            .filter(([, count]) => count > 0)
                            .map(([key, count]) => (
                              <Badge key={key} tone={RECOMMENDATION[key] ?? "neutral"}>
                                {t(`recommendations.${key}`)} · {formatNumber(count, lang)}
                              </Badge>
                            ))}
                        </span>
                      </div>
                    ) : (
                      <span className="text-xs text-muted">{t("noInterviews")}</span>
                    )}
                  </td>
                ))}
              </tr>
            </tbody>
          ) : null}
        </table>
      </div>
      <p className="max-w-3xl text-xs leading-5 text-muted">{t("note")}</p>
    </div>
  );
}
