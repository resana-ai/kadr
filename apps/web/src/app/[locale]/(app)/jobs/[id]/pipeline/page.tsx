import { Skeleton } from "@resana/ui/feedback";
import { getLocale } from "next-intl/server";
import { Suspense } from "react";
import { PageInsight } from "@/components/page-ai";
import { Board } from "@/components/pipeline/board";
import { apiGet, apiGetAll } from "@/lib/api/server";
import type { Card, Job, Pipeline } from "@/lib/types";

async function PipelineBoard({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ app?: string }> }) {
  const [{ id }, { app }] = await Promise.all([params, searchParams]);
  const [job, pipeline, cards] = await Promise.all([
    apiGet<Job>(`/v1/jobs/${id}`),
    apiGet<Pipeline>(`/v1/jobs/${id}/pipeline`),
    apiGetAll<Card>(`/v1/jobs/${id}/applications?limit=100&status=active,rejection_scheduled,hired,rejected,withdrawn`),
  ]);
  const locale = await getLocale();
  const active = cards.filter((card) => card.status === "active");
  const count = (test: (card: Card) => boolean) => active.filter(test).length;
  return (
    <div className="flex flex-col gap-5">
      <PageInsight
        locale={locale}
        surface="pipeline"
        task="suggest"
        title={locale === "en" ? job.title_en || job.title : job.title}
        heading={locale === "fa" ? "نظر هوش مصنوعی درباره‌ی این آگهی" : "What the AI sees in this job"}
        instruction="This is one job's hiring pipeline, in counts only. Say where it stands, what is stuck and the recruiter's next step. Never rank or judge people: a person confirms every band and every rejection."
        context={{
          active_applications: active.length,
          by_stage: pipeline.stages.map((stage) => ({
            stage: locale === "en" ? stage.name_en || stage.name : stage.name,
            people: count((card) => card.stage_id === stage.id),
            past_the_stage_deadline: count((card) => card.stage_id === stage.id && card.sla_breached),
          })),
          by_screening_band: {
            A: count((card) => card.band === "A"),
            B: count((card) => card.band === "B"),
            C: count((card) => card.band === "C"),
            not_enough_evidence: count((card) => card.band === "insufficient"),
            not_screened_yet: count((card) => card.band === null),
          },
          waiting_for_a_person_to_review: count((card) => card.needs_review),
          longest_days_in_a_stage: Math.max(0, ...active.map((card) => card.days_in_stage)),
          headcount: job.headcount ?? null,
        }}
      />
      <Board job={job} initial={{ pipeline, cards }} openApplication={app && /^app_[0-9A-Z]+$/.test(app) ? app : null} />
    </div>
  );
}

function BoardSkeleton() {
  return (
    <div className="flex gap-3 overflow-hidden">
      {Array.from({ length: 5 }, (_, i) => (
        <Skeleton key={i} className="h-[60dvh] w-72 shrink-0 rounded-card" />
      ))}
    </div>
  );
}

export default function PipelinePage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ app?: string }> }) {
  return (
    <Suspense fallback={<BoardSkeleton />}>
      <PipelineBoard params={params} searchParams={searchParams} />
    </Suspense>
  );
}
