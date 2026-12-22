import { PanelHeader } from "@/components/hiring-scene";
import { Badge } from "@resana/ui/badge";
import { buttonClass } from "@resana/ui/button";
import { Avatar, EmptyState, Skeleton } from "@resana/ui/feedback";
import { relativeTime } from "@resana/ui/jalali";
import { ChevronLeft, CopyCheck, MapPin, Search, Undo2, UserPlus } from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { PageHeader } from "@/components/page-header";
import { Link } from "@/i18n/navigation";
import { apiGet } from "@/lib/api/server";
import { inboxOffset } from "@/lib/inbox-filters";
import type { CandidateListItem, Page } from "@/lib/types";

type Search = Promise<{ q?: string; tag?: string; city?: string; cursor?: string }>;

const pageSize = 30;

function directoryQuery(raw: Awaited<Search>) {
  const value = (text: unknown, limit: number) => typeof text === "string" ? text.trim().slice(0, limit) : "";
  return { q: value(raw.q, 200), tag: value(raw.tag, 60), city: value(raw.city, 100), offset: inboxOffset(raw.cursor) };
}

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "candidates" });
  return { title: t("title") };
}

async function Results({ searchParams }: { searchParams: Search }) {
  const { q, tag, city, offset } = directoryQuery(await searchParams);
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("candidates");
  const filters = Object.fromEntries(Object.entries({ q, tag, city }).filter(([, v]) => v)) as Record<string, string>;
  const query = new URLSearchParams({ limit: String(pageSize), ...filters });
  if (offset) query.set("cursor", String(offset));
  const filtered = Object.keys(filters).length > 0;
  function route(cursor: string) {
    const query = new URLSearchParams(filters);
    if (cursor) query.set("cursor", cursor);
    return query.size ? `/candidates?${query}` : "/candidates";
  }
  const page = await apiGet<Page<CandidateListItem>>(`/v1/candidates?${query.toString()}`);
  if (offset && page.items.length === 0) {
    return (
      <div className="surface-card">
        <EmptyState art="people" title={locale === "fa" ? "این صفحه دیگر نتیجه‌ای ندارد" : "This page has no more results"}
          description={locale === "fa" ? "با همین فیلترها به صفحه اول برگردید." : "Return to the first page with the same filters."}
          action={<Link href={route("")} className={buttonClass({ variant: "outline" })}>{locale === "fa" ? "صفحه اول" : "First page"}</Link>}
        />
      </div>
    );
  }
  if (page.items.length === 0) {
    return (
      <div className="surface-card">
        <EmptyState art="people" title={filtered ? t("emptySearchTitle") : t("emptyTitle")} description={filtered ? t("emptySearchBody") : t("emptyBody")}
          action={
            <Link href={filtered ? "/candidates" : "/quick-add"} className={buttonClass({ variant: filtered ? "outline" : "primary" })}>
              {filtered ? <Undo2 className="size-4" strokeWidth={1.75} aria-hidden /> : <UserPlus className="size-4" strokeWidth={1.75} aria-hidden />}
              {t(filtered ? "showAll" : "quickAdd")}
            </Link>
          }
        />
      </div>
    );
  }
  const current = Math.floor(offset / pageSize) + 1;
  const pages = Math.ceil((page.total ?? 0) / pageSize);
  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
        <p role="status" className="text-muted tabular-nums">
          {(page.total ?? page.items.length).toLocaleString(locale === "fa" ? "fa-IR" : "en")}{" "}
          {locale === "fa" ? "کاندید" : page.total === 1 ? "candidate" : "candidates"}
        </p>
        {filtered ? (
          <Link href="/candidates" className="underline underline-offset-4">
            {locale === "fa" ? "پاک کردن همه‌ی فیلترها" : "Clear all filters"}
          </Link>
        ) : null}
      </div>
      <ul className="surface-card motion-list divide-y divide-line overflow-hidden">
        {page.items.map((c) => (
          <li key={c.id}>
            <Link href={`/candidates/${c.id}`} className="group flex items-center gap-4 px-5 py-4 transition-colors hover:bg-fg/[0.02]">
              <Avatar name={c.name} size={40} />
              <div className="min-w-0 flex-1">
                <p className="flex flex-wrap items-baseline gap-x-2">
                  <span className="truncate font-bold group-hover:text-accent">{c.name}</span>
                  {c.name_latin && c.name_latin !== c.name ? <span className="truncate text-sm text-muted">{c.name_latin}</span> : null}
                </p>
                <p className="mt-0.5 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm text-muted">
                  {c.headline ? <span className="truncate">{c.headline}</span> : null}
                  {c.city ? (
                    <span className="inline-flex items-center gap-1">
                      <MapPin className="size-3.5" strokeWidth={1.75} aria-hidden />
                      {c.city}
                    </span>
                  ) : null}
                </p>
              </div>
              <div className="hidden flex-wrap justify-end gap-1.5 md:flex">
                {c.tags.slice(0, 3).map((name) => (
                  <Badge key={name} tone="violet">
                    {name}
                  </Badge>
                ))}
              </div>
              <div className="hidden w-40 shrink-0 text-end text-sm sm:block">
                <p className="font-medium">{t("applications", { count: c.applications })}</p>
                <p className="text-xs text-muted">{t("updated", { when: relativeTime(c.updated_at, locale) })}</p>
              </div>
              <ChevronLeft className="size-4 shrink-0 text-muted ltr:rotate-180" aria-hidden />
            </Link>
          </li>
        ))}
      </ul>
      {offset > 0 || page.next_cursor ? (
        <nav className="flex flex-wrap items-center justify-center gap-3" aria-label={locale === "fa" ? "صفحه‌های کاندیدها" : "Candidate pages"}>
          {offset > 0 ? (
            <Link href={route(offset > pageSize ? String(offset - pageSize) : "")} rel="prev" className={buttonClass({ variant: "outline", className: "min-h-11" })}>
              {locale === "fa" ? "صفحه قبل" : "Previous page"}
            </Link>
          ) : null}
          {pages > 1 ? (
            <span className="text-sm tabular-nums text-muted">
              {locale === "fa"
                ? `صفحه ${current.toLocaleString("fa")} از ${pages.toLocaleString("fa")}`
                : `Page ${current.toLocaleString("en")} of ${pages.toLocaleString("en")}`}
            </span>
          ) : null}
          {page.next_cursor ? (
            <Link href={route(page.next_cursor)} rel="next" className={buttonClass({ variant: "outline", className: "min-h-11" })}>
              {locale === "fa" ? "صفحه بعد" : "Next page"}
            </Link>
          ) : null}
        </nav>
      ) : null}
    </div>
  );
}

function ResultsSkeleton() {
  return (
    <div className="surface-card divide-y divide-line">
      {Array.from({ length: 6 }, (_, i) => (
        <div key={i} className="flex items-center gap-4 px-5 py-4">
          <Skeleton className="size-10 rounded-full" />
          <div className="flex-1 space-y-2">
            <Skeleton className="h-4 w-48" />
            <Skeleton className="h-3 w-72" />
          </div>
        </div>
      ))}
    </div>
  );
}

export default async function CandidatesPage({ params, searchParams }: { params: Promise<{ locale: string }>; searchParams: Search }) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "candidates" });
  const { q, tag, city, offset } = directoryQuery(await searchParams);
  return (
    <div className="mx-auto max-w-6xl">
      <PanelHeader compact initial={0} review="pipeline_insights">
        <PageHeader tile={false}
          title={t("title")}
          description={t("description")}
          actions={
            <>
              <Link href="/duplicates" className={buttonClass({ variant: "ghost" })}>
                <CopyCheck className="size-4" strokeWidth={1.75} aria-hidden />
                {t("duplicates")}
              </Link>
              <Link href="/quick-add" className={buttonClass({ variant: "primary" })}>
                <UserPlus className="size-4" strokeWidth={1.75} aria-hidden />
                {t("quickAdd")}
              </Link>
            </>
          }
        />
      </PanelHeader>
      <form role="search" action="" key={JSON.stringify([q,tag,city])} className="mb-3 grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] gap-2 md:grid-cols-[minmax(0,1fr)_9rem_9rem_auto]">
        <label htmlFor="candidate-search" className="sr-only">
          {t("searchLabel")}
        </label>
        <div className="relative col-span-full min-w-0 md:col-span-1">
          <Search className="pointer-events-none absolute start-3 top-1/2 size-4 -translate-y-1/2 text-muted" aria-hidden />
          <input
            id="candidate-search"
            name="q"
            maxLength={200}
            type="search"
            defaultValue={q ?? ""}
            placeholder={t("searchPlaceholder")}
            className="h-11 w-full rounded-control border border-line bg-surface ps-9 pe-3 text-sm outline-none transition-[border-color,box-shadow] focus:border-accent focus:ring-4 focus:ring-accent/15"
          />
        </div>
        <label htmlFor="candidate-tag" className="sr-only">
          {t("tagFilter")}
        </label>
        <input
          id="candidate-tag"
          name="tag"
          maxLength={60}
          defaultValue={tag ?? ""}
          placeholder={t("tagFilter")}
          className="h-11 min-w-0 w-full rounded-control border border-line bg-surface px-3 text-sm outline-none transition-[border-color,box-shadow] focus:border-accent focus:ring-4 focus:ring-accent/15"
        />
        <label htmlFor="candidate-city" className="sr-only">
          {t("cityFilter")}
        </label>
        <input
          id="candidate-city"
          name="city"
          maxLength={100}
          defaultValue={city ?? ""}
          placeholder={t("cityFilter")}
          className="h-11 min-w-0 w-full rounded-control border border-line bg-surface px-3 text-sm outline-none transition-[border-color,box-shadow] focus:border-accent focus:ring-4 focus:ring-accent/15"
        />
        <button type="submit" className={buttonClass({ variant: "solid", className: "h-11" })}>
          {t("searchButton")}
        </button>
      </form>
      <p className="mb-5 text-xs leading-6 text-muted">
        {locale === "fa"
          ? "فقط کاندیدهایی نمایش داده می‌شوند که اجازه مشاهده نامشان را دارید."
          : "Only candidates whose names you can view appear in this directory."}
      </p>
      <Suspense key={JSON.stringify([q,tag,city,offset])} fallback={<ResultsSkeleton />}>
        <Results searchParams={searchParams} />
      </Suspense>
    </div>
  );
}
