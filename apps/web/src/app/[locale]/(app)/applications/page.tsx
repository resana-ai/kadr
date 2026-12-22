import { Suspense } from "react";
import { ApplicationQueue } from "@/components/application-queue";
import { PageHeader } from "@/components/page-header";
import { PanelHeader } from "@/components/hiring-scene";
import { Link } from "@/i18n/navigation";
import { Plus } from "lucide-react";

type Props = {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Record<string, string | undefined>>;
};

async function Results({ query }: { query: Props["searchParams"] }) {
  return <ApplicationQueue filters={await query} />;
}

export default async function Applications({ params, searchParams }: Props) {
  const fa = (await params).locale === "fa";
  return (
    <div className="mx-auto max-w-7xl">
      <PanelHeader initial={0} review="pipeline_insights">
        <PageHeader
          title={fa ? "صندوق ورودی" : "Applicant inbox"}
          description={
            fa
              ? "معرفی‌های جدید و درخواست‌هایی که پیگیری لازم دارند، از همه‌ی آگهی‌ها."
              : "Follow up on transfers and overdue applications across all your jobs."
          }
          actions={
            <Link
              className="btn-primary flex items-center gap-2 rounded-xl px-4 py-3 text-sm"
              href="/quick-add"
            >
              <Plus size={17} />
              {fa ? "افزودن کاندید" : "Add candidate"}
            </Link>
          }
        />
      </PanelHeader>
      <Suspense fallback={<div className="h-24 animate-pulse rounded-xl bg-surface" />}>
        <Results query={searchParams} />
      </Suspense>
    </div>
  );
}
