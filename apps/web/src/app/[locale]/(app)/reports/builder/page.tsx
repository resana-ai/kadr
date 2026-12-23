import { Skeleton } from "@resana/ui/feedback";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { PageHeader } from "@/components/page-header";
import { ReportBuilder, type ReportOptions, type SavedReport } from "@/components/report-builder/builder";
import { apiGet } from "@/lib/api/server";

type Params = Promise<{ locale: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "reportBuilder" });
  return { title: t("title") };
}

async function Builder() {
  const [options, saved] = await Promise.all([
    apiGet<ReportOptions>("/v1/report-builder/options"),
    apiGet<{ items: SavedReport[] }>("/v1/saved-reports"),
  ]);
  return <ReportBuilder options={options} saved={saved.items} />;
}

export default async function ReportBuilderPage({ params }: { params: Params }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "reportBuilder" });
  return (
    <div className="mx-auto max-w-7xl">
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<Skeleton className="h-[36rem] rounded-card" />}>
        <Builder />
      </Suspense>
    </div>
  );
}
