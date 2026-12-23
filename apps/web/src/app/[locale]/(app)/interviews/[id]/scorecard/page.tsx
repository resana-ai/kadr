import { Badge } from "@resana/ui/badge";
import { buttonClass } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { formatDateTime } from "@resana/ui/jalali";
import { CheckCircle2, EyeOff, ListChecks, MessagesSquare } from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { ScorecardForm } from "@/components/interviews/scorecard-form";
import { PageHeader } from "@/components/page-header";
import { Link } from "@/i18n/navigation";
import { apiGet } from "@/lib/api/server";
import type { InterviewItem, ScorecardList } from "@/lib/types";

type Params = Promise<{ locale: string; id: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "interviews.scorecard" });
  return { title: t("title") };
}

const TONE: Record<string, "danger" | "copper" | "sky" | "success"> = { strong_no: "danger", no: "copper", yes: "sky", strong_yes: "success" };

export default async function ScorecardPage({ params }: { params: Params }) {
  const { id } = await params;
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("interviews");
  const [interview, cards] = await Promise.all([
    apiGet<InterviewItem>(`/v1/interviews/${id}`),
    apiGet<ScorecardList>(`/v1/interviews/${id}/scorecards`),
  ]);
  const job = locale === "en" ? interview.job_title_en || interview.job_title : interview.job_title;
  const attributes = interview.kit?.attributes ?? [];
  const questions = interview.kit?.questions ?? [];
  const mine = cards.items.find((c) => c.id === interview.my_scorecard_id);
  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader
        crumbs={[{ href: "/interviews", label: t("title") }]}
        title={t("scorecard.title")}
        description={t("scorecard.for", { candidate: interview.candidate_name, job })}
        actions={
          <Link href={`/applications/${interview.application_id}/debrief`} className={buttonClass({ variant: "outline" })}>
            <MessagesSquare className="size-4" strokeWidth={1.75} aria-hidden />
            {t("debrief")}
          </Link>
        }
      />
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[1.6fr_1fr]">
        <Card>
          <CardBody>
            {mine ? (
              <div className="flex flex-col gap-4">
                <p className="flex items-center gap-2 font-bold text-success-700 dark:text-success">
                  <CheckCircle2 className="size-5" aria-hidden />
                  {t("scorecard.submitted")}
                </p>
                <p className="text-sm text-muted">{t("scorecard.editableUntil", { when: formatDateTime(mine.editable_until, locale) })}</p>
              </div>
            ) : interview.is_interviewer ? (
              <ScorecardForm interviewId={interview.id} attributes={attributes} />
            ) : (
              <p className="text-sm text-muted">{t("scorecard.blind")}</p>
            )}
          </CardBody>
        </Card>
        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader title={t("scorecard.kit")} icon={<ListChecks className="size-4" strokeWidth={1.75} />} />
            <CardBody className="text-sm">
              {questions.length ? (
                <>
                  <p className="mb-2 text-xs font-medium text-muted">{t("scorecard.questions")}</p>
                  <ol className="list-decimal space-y-2 ps-5">
                    {questions.map((q) => (
                      <li key={q} dir="auto">{q}</li>
                    ))}
                  </ol>
                </>
              ) : (
                <p className="text-muted">{t("scorecard.noKit")}</p>
              )}
            </CardBody>
          </Card>
          <Card>
            <CardHeader
              title={t("scorecard.others")}
              description={t("scorecard.waiting", { submitted: cards.submitted, expected: cards.expected })}
              icon={cards.hidden ? <EyeOff className="size-4" strokeWidth={1.75} /> : <MessagesSquare className="size-4" strokeWidth={1.75} />}
            />
            {cards.hidden ? (
              <CardBody className="text-sm text-muted">{t("scorecard.blind")}</CardBody>
            ) : (
              <ul className="divide-y divide-line">
                {cards.items.map((card) => (
                  <li key={card.id} className="px-5 py-4 text-sm">
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-bold">{card.interviewer}</span>
                      <Badge tone={TONE[card.recommendation] ?? "neutral"}>{t(`scorecard.recommendations.${card.recommendation}`)}</Badge>
                    </div>
                    <ul className="mt-2 flex flex-col gap-1 text-muted">
                      {card.attributes.map((a) => (
                        <li key={a.name} className="flex justify-between gap-2">
                          <span>{a.name}</span>
                          <span className="font-latin font-bold tabular-nums text-fg">{a.rating}/4</span>
                        </li>
                      ))}
                    </ul>
                    {card.notes ? <p className="mt-2 whitespace-pre-line">{card.notes}</p> : null}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}
