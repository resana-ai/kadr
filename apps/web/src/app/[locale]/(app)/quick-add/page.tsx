import { Card, CardBody } from "@resana/ui/card";
import type { Metadata } from "next";
import { getTranslations } from "next-intl/server";
import { QuickAddForm } from "@/components/candidates/quick-add-form";
import { PageHeader } from "@/components/page-header";
import { apiTry } from "@/lib/api/server";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "quickAdd" });
  return { title: t("title") };
}

export default async function QuickAddPage({ searchParams }: { searchParams: Promise<{ job?: string }> }) {
  const t = await getTranslations("quickAdd");
  const { job } = await searchParams;
  const chosen = job && /^job_[0-9A-Z]+$/.test(job) ? await apiTry<{ id: string; title: string; status: string }>(`/v1/jobs/${job}`) : null;
  const initial = chosen && ["open", "paused"].includes(chosen.status) ? chosen : undefined;
  return (
    <div className="mx-auto max-w-3xl">
      <PageHeader title={t("title")} description={t("description")} />
      <Card>
        <CardBody>
          <QuickAddForm initialJob={initial} />
        </CardBody>
      </Card>
    </div>
  );
}
