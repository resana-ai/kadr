import { Skeleton } from "@resana/ui/feedback";
import { Suspense } from "react";
import { JobEditor } from "@/components/jobs/job-editor";
import { env } from "@/lib/env";
import { readSession } from "@/lib/session";
import type { Job } from "@/lib/types";
import { notFound } from "next/navigation";

async function Editor({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ fresh?: string }> }) {
  const [{ id }, sp, session] = await Promise.all([params, searchParams, readSession()]);
  const res = await fetch(`${env.apiUrl}/v1/jobs/${id}`, {
    headers: { Authorization: `Bearer ${session.token ?? ""}`, "X-Resana-Org": session.org ?? "" },
    cache: "no-store",
  });
  if (!res.ok) notFound();
  const job = (await res.json()) as Job;
  return <JobEditor initial={job} etag={res.headers.get("etag") ?? `"${job.version}"`} fresh={sp.fresh === "1"} />;
}

export default function EditPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ fresh?: string }> }) {
  return (
    <Suspense fallback={<Skeleton className="h-[40rem] rounded-card" />}>
      <Editor params={params} searchParams={searchParams} />
    </Suspense>
  );
}
