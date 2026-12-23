import { Skeleton } from "@resana/ui/feedback";
import { Suspense } from "react";
import { KitsEditor } from "@/components/jobs/kits-editor";
import { apiGet } from "@/lib/api/server";
import type { Job, Pipeline } from "@/lib/types";

async function Kits({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [job, pipeline] = await Promise.all([apiGet<Job>(`/v1/jobs/${id}`), apiGet<Pipeline>(`/v1/jobs/${id}/pipeline`)]);
  return <KitsEditor stages={pipeline.stages} editable={Boolean(job.capabilities.manage) && job.status !== "archived"} />;
}

export default function KitsPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense
      fallback={
        <div className="flex flex-col gap-6">
          <Skeleton className="h-24 rounded-card" />
          <Skeleton className="h-64 rounded-card" />
        </div>
      }
    >
      <Kits params={params} />
    </Suspense>
  );
}
