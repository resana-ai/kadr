import { Skeleton } from "@resana/ui/feedback";
import { Suspense } from "react";
import { PublishPanel } from "@/components/jobs/publish-panel";
import { ReferralsPanel } from "@/components/jobs/referrals-panel";
import { apiGet } from "@/lib/api/server";
import type { Job, Me } from "@/lib/types";

async function Panel({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [job, me] = await Promise.all([apiGet<Job>(`/v1/jobs/${id}`), apiGet<Me>("/v1/me")]);
  const approvalRequired = Boolean(me.org_settings.job_approval) && job.approved_version !== job.content_version && job.status === "draft";
  return (
    <div className="flex flex-col gap-6">
      <PublishPanel jobId={job.id} jobStatus={job.status} approvalRequired={approvalRequired} unresolvedFlags={job.unresolved_flags.length} />
      {job.status !== "draft" ? <ReferralsPanel jobId={job.id} canManage={Boolean(job.capabilities.manage)} /> : null}
    </div>
  );
}

export default function PublishPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton className="h-[36rem] rounded-card" />}>
      <Panel params={params} />
    </Suspense>
  );
}
