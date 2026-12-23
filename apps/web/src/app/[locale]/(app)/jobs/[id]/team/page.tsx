import { Skeleton } from "@resana/ui/feedback";
import { Suspense } from "react";
import { TeamEditor } from "@/components/jobs/team-editor";
import { apiGet } from "@/lib/api/server";
import type { Job, Member } from "@/lib/types";

async function Team({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [job, members] = await Promise.all([apiGet<Job>(`/v1/jobs/${id}`), apiGet<{ items: Member[] }>("/v1/members")]);
  return (
    <TeamEditor
      jobId={job.id}
      initial={job.team.map((m) => ({ user_id: m.user_id, role_in_job: m.role_in_job }))}
      members={members.items}
      canEdit={Boolean(job.capabilities.manage)}
    />
  );
}

export default function TeamPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<Skeleton className="h-96 max-w-3xl rounded-card" />}>
      <Team params={params} />
    </Suspense>
  );
}
