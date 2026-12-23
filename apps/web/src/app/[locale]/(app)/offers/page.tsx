import { buttonClass } from "@resana/ui/button";
import { PanelHeader } from "@/components/hiring-scene";
import { EmptyState, Skeleton } from "@resana/ui/feedback";
import { formatDate, formatToman } from "@resana/ui/jalali";
import { ChevronLeft, Users } from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { HistoryFilters, HistoryPager } from "@/components/history-controls";
import { OfferStatusBadge } from "@/components/offers/status";
import { PageHeader } from "@/components/page-header";
import { Link } from "@/i18n/navigation";
import { apiGet } from "@/lib/api/server";
import { historySearch, OFFER_GROUPS, type HistoryParams, type HistorySearch } from "@/lib/history-search";
import type { OfferItem } from "@/lib/types";

type Search = Promise<HistoryParams>;

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "offers" });
  return { title: t("title") };
}

async function OfferList({ search }: { search: HistorySearch }) {
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("offers");
  const data = await apiGet<{ items: OfferItem[]; total: number; next_cursor: string | null }>(search.api);
  const pager = <HistoryPager search={search} firstCreated={data.items[0]?.created_at} total={data.total} next={data.next_cursor} empty={!data.items.length} />;
  if (!data.items.length && !search.filtered && !search.invalid && search.page === 1) {
    return (
      <div className="surface-card">
        <EmptyState art="document" title={t("empty")} description={t("emptyHint")}
          action={
            <Link href="/applications" className={buttonClass({ variant: "primary" })}>
              <Users className="size-4" strokeWidth={1.75} aria-hidden />
              {t("toApplications")}
            </Link>
          }
        />
      </div>
    );
  }
  if (!data.items.length) return pager;
  return (
    <>
    {pager}
    <ul className="surface-card divide-y divide-line overflow-hidden">
      {data.items.map((offer) => (
        <li key={offer.id}>
          <Link
            href={offer.amount_hidden && !offer.approval?.can_decide
              ? `/jobs/${encodeURIComponent(offer.job_id)}/pipeline?app=${encodeURIComponent(offer.application_id)}`
              : search.href(search.page, "/offers/" + encodeURIComponent(offer.id), undefined, data.items[0]?.created_at)}
            className="group flex flex-wrap items-center gap-4 px-5 py-4 transition-colors hover:bg-fg/[0.02]"
          >
            <div className="min-w-0 flex-1">
              <p className="truncate font-bold group-hover:text-accent">{offer.candidate_name}</p>
              <p className="truncate text-sm text-muted">{locale === "en" ? offer.job_title_en || offer.job_title : offer.job_title}</p>
            </div>
            <div className="text-end text-sm">
              <p className="font-bold tabular-nums">{offer.salary ? formatToman(offer.salary.amount, locale) : t("amountHidden")}</p>
              <p className="text-xs text-muted">
                {offer.status === "sent" && offer.expires_at
                  ? t("expires", { date: formatDate(offer.expires_at, locale) })
                  : offer.start_date
                    ? t("starts", { date: formatDate(offer.start_date, locale) })
                    : formatDate(offer.created_at, locale)}
              </p>
            </div>
            <OfferStatusBadge status={offer.status} />
            <ChevronLeft className="size-4 text-muted ltr:rotate-180" aria-hidden />
          </Link>
        </li>
      ))}
    </ul>
    </>
  );
}

export default async function OffersPage({ params, searchParams }: { params: Promise<{ locale: string }>; searchParams: Search }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "offers" });
  const search = historySearch("offers", await searchParams);
  const current = search.show;
  return (
    <div className="mx-auto max-w-6xl">
      <PanelHeader compact initial={2} review="offer_checks">
        <PageHeader tile={false}
          title={t("title")}
          description={t("description")}
          actions={
            <nav aria-label={t("title")} className="inline-flex rounded-control border border-line bg-surface p-1 text-sm">
              {(Object.keys(OFFER_GROUPS) as (keyof typeof OFFER_GROUPS)[]).map((key) => (
                <Link
                  key={key}
                  href={search.href(1, "/offers", key)}
                  aria-current={current === key ? "page" : undefined}
                  className={`inline-flex min-h-11 items-center rounded-[0.4375rem] px-4 py-1.5 ${current === key ? "bg-fg text-bg" : "text-muted hover:text-fg"}`}
                >
                  {t(`filters.${key}`)}
                </Link>
              ))}
            </nav>
          }
        />
      </PanelHeader>
      <div className="flex min-w-0 flex-col gap-4">
        <HistoryFilters search={search} />
        <Suspense key={search.api} fallback={<Skeleton className="h-80 rounded-card" />}>
          <OfferList search={search} />
        </Suspense>
      </div>
    </div>
  );
}
