import { notFound } from "next/navigation";
import { validSegments } from "@/lib/route-segments";
import { PanelHeader } from "@/components/hiring-scene";
import { publicRoles } from "@/lib/copilot-launcher";
import { Skeleton } from "@resana/ui/feedback";
import { MapPin } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { JobStatusBadge } from "@/components/chips";
import { JobActions } from "@/components/jobs/job-actions";
import { JobTabs } from "@/components/jobs/job-tabs";
import { Link } from "@/i18n/navigation";
import { apiGet } from "@/lib/api/server";
import type { Job } from "@/lib/types";

async function Header({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  if (!validSegments([id])) notFound();
  const t = await getTranslations("jobs");
  const job = await apiGet<Job>(`/v1/jobs/${id}`, { concealForbidden: true });
  return (
    <div className="border-b border-line">
      <PanelHeader compact initial={job.status === "open" ? 1 : 0} review="kadr_roles" subject={publicRoles([job])[0]}>
        <div className="flex items-start justify-between gap-3 pb-2">
          <div className="min-w-0 flex-1">
            <Link href="/jobs" className="text-sm text-muted hover:text-fg">
              {t("title")}
            </Link>
            <div className="mt-1 flex flex-wrap items-center gap-3">
              <h1 dir="auto" className="min-w-0 text-balance text-xl font-bold tracking-tight [overflow-wrap:anywhere] sm:text-2xl">{job.title}</h1>
              <JobStatusBadge status={job.status} />
            </div>
            <p className="mt-1 flex items-center gap-1.5 text-sm text-muted">
              <MapPin className="size-3.5" strokeWidth={1.75} aria-hidden />
              {[job.city ?? job.location, t(`remote.${job.remote_type}`), t(`employment.${job.employment_type}`)].filter(Boolean).join(" · ")}
            </p>
          </div>
          <JobActions jobId={job.id} status={job.status} canManage={Boolean(job.capabilities.manage)} />
        </div>
      </PanelHeader>
      <JobTabs jobId={job.id} counts={{ review: job.counts.needs_review }} />
    </div>
  );
}

export default function JobLayout({ children, params }: { children: ReactNode; params: Promise<{ id: string }> }) {
  return (
    <div className="mx-auto flex max-w-[96rem] flex-col gap-6">
      <Suspense
        fallback={
          <div className="flex flex-col gap-3 border-b border-line pb-14">
            <Skeleton className="h-4 w-20" />
            <Skeleton className="h-8 w-full max-w-80" />
          </div>
        }
      >
        <Header params={params} />
      </Suspense>
      {children}
    </div>
  );
}
