import { Badge } from "@resana/ui/badge";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/feedback";
import { formatDateTime, formatNumber } from "@resana/ui/jalali";
import { cn } from "@resana/ui/cn";
import { MessageSquareText, Sparkles, Table2, ThumbsUp } from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { PageHeader } from "@/components/page-header";
import { apiGet } from "@/lib/api/server";
import type { Debrief } from "@/lib/types";

type Params = Promise<{ locale: string; id: string }>;

const ORDER = ["strong_yes", "yes", "no", "strong_no"] as const;
const BAR: Record<string, string> = { strong_yes: "bg-success", yes: "bg-sky", no: "bg-copper", strong_no: "bg-red-copper" };
const CELL = ["", "bg-red-copper/15 text-danger-700 dark:text-red-copper", "bg-copper/15 text-copper-700 dark:text-copper", "bg-sky/15 text-sky-700 dark:text-sky", "bg-success/15 text-success-700 dark:text-success"];

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "interviews.debriefPage" });
  return { title: t("title") };
}

export default async function DebriefPage({ params }: { params: Params }) {
  const { id } = await params;
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("interviews");
  const data = await apiGet<Debrief>(`/v1/applications/${id}/debrief`);
  const interviewers = data.scorecards;
  const total = Object.values(data.recommendations).reduce((a, b) => a + b, 0);
  const index = new Map(data.scorecards.map((card, i) => [card.id, i + 1]));
  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <PageHeader crumbs={[{ href: "/interviews", label: t("title") }]} title={t("debriefPage.title")} />
      {interviewers.length === 0 ? (
        <div className="surface-card">
          <EmptyState art="inbox" title={t("debriefPage.noScorecards")} />
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.5fr_1fr]">
            <Card>
              <CardHeader title={t("debriefPage.summary")} description={t("debriefPage.summaryHint")} icon={<Sparkles className="size-4" strokeWidth={1.75} />} />
              <CardBody>
                {data.summary.available && data.summary.sentences.length ? (
                  <ul className="flex flex-col gap-3">
                    {data.summary.sentences.map((s, i) => (
                      <li key={i} className="leading-7">
                        {s.text}{" "}
                        {s.refs.map((ref) => (
                          <sup key={ref} className="ms-0.5 rounded bg-accent/10 px-1 font-latin text-[0.65rem] font-bold text-accent">
                            {index.get(ref) ?? "?"}
                          </sup>
                        ))}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-sm text-muted">{t("debriefPage.summaryUnavailable")}</p>
                )}
              </CardBody>
            </Card>
            <Card>
              <CardHeader title={t("debriefPage.recommendations")} icon={<ThumbsUp className="size-4" strokeWidth={1.75} />} />
              <CardBody className="flex flex-col gap-3">
                {ORDER.map((key) => {
                  const count = data.recommendations[key] ?? 0;
                  return (
                    <div key={key}>
                      <div className="mb-1 flex justify-between text-sm">
                        <span>{t(`scorecard.recommendations.${key}`)}</span>
                        <span className="font-bold tabular-nums">{formatNumber(count, locale)}</span>
                      </div>
                      <div className="h-2 overflow-hidden rounded-full bg-fg/5" role="presentation">
                        <div className={cn("h-full rounded-full", BAR[key])} style={{ width: `${total ? (count / total) * 100 : 0}%` }} />
                      </div>
                    </div>
                  );
                })}
                <ol className="mt-2 flex flex-col gap-1 border-t border-line pt-3 text-sm">
                  {data.scorecards.map((card, i) => (
                    <li key={card.id} className="flex items-center justify-between gap-2">
                      <span>
                        <span className="me-2 font-latin text-xs font-bold text-accent">{i + 1}</span>
                        {card.interviewer}
                      </span>
                      <Badge tone={card.recommendation.endsWith("no") ? "danger" : "success"}>{t(`scorecard.recommendations.${card.recommendation}`)}</Badge>
                    </li>
                  ))}
                </ol>
              </CardBody>
            </Card>
          </div>

          <Card>
            <CardHeader title={t("debriefPage.matrix")} icon={<Table2 className="size-4" strokeWidth={1.75} />} />
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-line bg-surface-2 text-start">
                    <th scope="col" className="px-5 py-3 text-start font-medium text-muted">
                      {t("debriefPage.attribute")}
                    </th>
                    {interviewers.map((card) => (
                      <th key={card.id} scope="col" className="px-3 py-3 text-center font-medium">
                        {card.interviewer}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {data.matrix.map((row) => (
                    <tr key={row.attribute}>
                      <th scope="row" className="px-5 py-3 text-start font-medium">
                        {row.attribute}
                      </th>
                      {row.ratings.map((cell) => (
                        <td key={cell.scorecard_id} className="px-3 py-2 text-center">
                          {cell.rating ? (
                            <span className={cn("inline-grid size-9 place-items-center rounded-xl font-latin font-bold", CELL[cell.rating])}>{cell.rating}</span>
                          ) : (
                            <span className="text-muted">—</span>
                          )}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Card>
        </>
      )}

      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title={t("debriefPage.votes")} icon={<ThumbsUp className="size-4" strokeWidth={1.75} />} />
          <ul className="divide-y divide-line text-sm">
            {data.votes.map((v) => (
              <li key={v.user_id} className="flex items-center justify-between px-5 py-3">
                <span>{v.name}</span>
                <Badge tone={v.vote.endsWith("no") ? "danger" : "success"}>{t(`scorecard.recommendations.${v.vote}`)}</Badge>
              </li>
            ))}
          </ul>
        </Card>
        <Card>
          <CardHeader title={t("debriefPage.notes")} icon={<MessageSquareText className="size-4" strokeWidth={1.75} />} />
          {data.notes.length === 0 ? (
            <CardBody className="text-sm text-muted">{t("debriefPage.noNotes")}</CardBody>
          ) : (
            <ul className="divide-y divide-line text-sm">
              {data.notes.map((n) => (
                <li key={n.id} className="px-5 py-3">
                  <p className="whitespace-pre-line">{n.body}</p>
                  <p className="mt-1 text-xs text-muted">{formatDateTime(n.at, locale)}</p>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
