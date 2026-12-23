import { Skeleton } from "@resana/ui/feedback";
import { Suspense } from "react";
import { EarlierApplicants, type EarlierList } from "@/components/earlier/earlier-applicants";
import { apiGet } from "@/lib/api/server";
import type { Job } from "@/lib/types";

async function Earlier({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [job, list] = await Promise.all([apiGet<Job>(`/v1/jobs/${id}`), apiGet<EarlierList>(`/v1/jobs/${id}/earlier-applicants`)]);
  return <EarlierApplicants jobId={id} open={job.status === "open"} initial={list} />;
}

export default function EarlierPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton className="h-64 rounded-card" />}>
      <Earlier params={params} />
    </Suspense>
  );
}
