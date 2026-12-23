import { Skeleton } from "@resana/ui/feedback";
import { Suspense } from "react";
import { type ApplicationForm, FormEditor } from "@/components/jobs/form-editor";
import { apiGet } from "@/lib/api/server";
import type { Job } from "@/lib/types";

async function Form({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const [job, form] = await Promise.all([apiGet<Job>(`/v1/jobs/${id}`), apiGet<ApplicationForm>(`/v1/jobs/${id}/application-form`)]);
  return <FormEditor jobId={job.id} initial={form} editable={Boolean(job.capabilities.manage) && job.status !== "archived"} />;
}

export default function FormPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense
      fallback={
        <div className="grid grid-cols-1 gap-6 xl:grid-cols-[1.25fr_1fr]">
          <Skeleton className="h-[32rem] rounded-card" />
          <Skeleton className="h-96 rounded-card" />
        </div>
      }
    >
      <Form params={params} />
    </Suspense>
  );
}
