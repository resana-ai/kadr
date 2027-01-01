import { PanelHeader } from "@/components/hiring-scene";
import { Badge, type BadgeTone } from "@resana/ui/badge";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/feedback";
import { relativeTime } from "@resana/ui/jalali";
import { FileArchive, FileSpreadsheet, History, Upload } from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { HistoryFilters, HistoryPager } from "@/components/history-controls";
import { ImportIssues, ImportRefresh, type ImportIssue } from "@/components/imports/import-issues";
import { ImportWizard } from "@/components/imports/import-wizard";
import { PageHeader } from "@/components/page-header";
import { apiGet } from "@/lib/api/server";
import { historySearch, type HistoryParams } from "@/lib/history-search";
import type { Me } from "@/lib/types";

interface ImportBatch {
  id: string;
  kind: "csv" | "zip";
  job_id: string;
  job_title: string | null;
  job_title_en?: string | null;
  status: string;
  total: number;
  succeeded: number;
  failed: number;
  errors: ImportIssue[];
  issue_count?: number;
  created_at: string;
}

const TONE: Record<string, BadgeTone> = {
  queued: "neutral",
  pending: "neutral",
  running: "sky",
  completed: "success",
  done: "success",
  partial: "copper",
  failed: "danger",
};

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "imports" });
  return { title: t("title") };
}

export default async function ImportsPage({ searchParams }: { searchParams: Promise<HistoryParams> }) {
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("imports");
  const me = await apiGet<Me>("/v1/me");
  if ((me.capabilities["candidates.merge_import"] ?? "none") === "none") {
    return (
      <EmptyState art="document" title={t("restricted")} description={t("requestAccess")} />
    );
  }
  const search = historySearch("imports", await searchParams);
  const batches = await apiGet<{ items: ImportBatch[]; total: number; next_cursor: string | null }>(search.api);
  const firstVisit = !batches.items.length && search.pristine;
  return (
    <div key={JSON.stringify([me.org.id, me.user.id, me.role])} className="mx-auto max-w-6xl">
      <PanelHeader compact initial={0}>
        <PageHeader tile={false} title={t("title")} description={t("description")} />
      </PanelHeader>
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
        <Card>
          <CardHeader title={t("new")} icon={<Upload className="size-4" strokeWidth={1.75} />} />
          <CardBody>
            <ImportWizard
              zipLimit={me.plan?.limits.zip_files}
              intakeLimit={me.plan?.zip_intake_limit}
              zipMaxBytes={me.plan?.zip_max_bytes}
            />
          </CardBody>
        </Card>
        <Card>
          <CardHeader title={t("history")} icon={<History className="size-4" strokeWidth={1.75} />} />
          <div className="flex min-w-0 flex-col gap-3 px-5 py-5">
            <HistoryFilters search={search} />
            <ImportRefresh />
            {!firstVisit && (
              <HistoryPager search={search} firstCreated={batches.items[0]?.created_at} total={batches.total} next={batches.next_cursor} empty={!batches.items.length} />
            )}
          </div>
          {firstVisit ? (
            <EmptyState art="document" title={t("empty")} className="py-10" />
          ) : (
            <ul className="divide-y divide-line">
              {batches.items.map((b) => {
                const Icon = b.kind === "csv" ? FileSpreadsheet : FileArchive;
                const count = b.issue_count ?? b.errors.length;
                const active = ["queued", "pending", "running"].includes(b.status);
                const issues = count > 0 || b.failed > 0;
                const status = !active && issues ? (b.succeeded ? "partial" : "failed") : b.status;
                return (
                  <li key={b.id} className="px-5 py-4 text-sm">
                    <div className="flex items-center gap-2">
                      <Icon className="size-4 shrink-0 text-muted" strokeWidth={1.75} aria-hidden />
                      <span className="min-w-0 flex-1 truncate font-bold">{(locale === "en" && b.job_title_en) || b.job_title || b.job_id}</span>
                      <Badge tone={TONE[status] ?? "neutral"}>{t.has(`status.${status}`) ? t(`status.${status}`) : t("status.unknown")}</Badge>
                    </div>
                    <p className="mt-1 text-muted">
                      {active
                        ? t("processing", { succeeded: b.succeeded })
                        : t("counts", { succeeded: b.succeeded, failed: b.failed, total: b.total })} · {relativeTime(b.created_at, locale)}
                    </p>
                    {count ? (
                      <ImportIssues key={count} id={b.id} count={count} initial={b.errors.slice(0, 20)} />
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}
        </Card>
      </div>
    </div>
  );
}
