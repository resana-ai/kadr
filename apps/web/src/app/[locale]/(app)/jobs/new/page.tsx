import { Skeleton } from "@resana/ui/feedback";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { NewJobForm } from "@/components/jobs/new-job-form";
import { PageHeader } from "@/components/page-header";
import type { Me } from "@/lib/types";
import { apiGet, apiTry } from "@/lib/api/server";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "newJob" });
  return { title: t("pageTitle") };
}

async function Form() {
  const me = await apiGet<Me>("/v1/me");
  if ((me.capabilities["job.create_draft"] ?? "none") === "none") {
    const t = await getTranslations("newJob");
    return <p role="status" data-slot="restricted-action" className="surface-card p-5">{t("needAccess")}</p>;
  }
  const templates = await apiTry<{ items: { id: string; name: string }[] }>("/v1/job-templates");
  return <NewJobForm templates={templates?.items ?? []} />;
}

export default async function NewJobPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "newJob" });
  const jobs = await getTranslations({ locale, namespace: "jobs" });
  return (
    <div className="mx-auto max-w-6xl">
      <PageHeader title={t("pageTitle")} description={t("pageDescription")} crumbs={[{ href: "/jobs", label: jobs("title") }]} />
      <Suspense fallback={<Skeleton className="h-[32rem] rounded-card" />}>
        <Form />
      </Suspense>
    </div>
  );
}
