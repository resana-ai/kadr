import Form from "next/form";
import { ChevronLeft, ChevronRight, Search } from "lucide-react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";
import type { HistorySearch } from "@/lib/history-search";

const linkClass = "inline-flex min-h-11 items-center justify-center gap-1 rounded-control border border-line px-3 text-sm font-medium hover:bg-surface-2";
const inputClass = "min-h-11 min-w-0 rounded-control border border-line bg-surface px-3 text-sm text-fg";

export function HistoryFilters({ search }: { search: HistorySearch }) {
  const t = useTranslations("historySearch");
  return (
    <Form role="search" action="" scroll={false} key={search.href(search.page)} className="flex min-w-0 flex-wrap items-end gap-2">
      <label className="flex min-w-0 flex-1 basis-52 flex-col gap-1 text-sm font-medium">
        {t("title")}
        <input name="q" type="search" dir="auto" defaultValue={search.q} maxLength={120} className={inputClass} />
      </label>
      {search.section === "offers" ? (
        <input type="hidden" name="show" value={search.show} />
      ) : (
        <>
          <label className="flex min-w-0 flex-1 basis-24 flex-col gap-1 text-sm font-medium">
            {t("file")}
            <select name="file_type" defaultValue={search.type} className={inputClass}>
              <option value="">{t("all")}</option>
              <option value="csv">CSV</option>
              <option value="zip">ZIP</option>
            </select>
          </label>
          <label className="flex min-w-0 flex-1 basis-36 flex-col gap-1 text-sm font-medium">
            {t("status")}
            <select name="status" defaultValue={search.phase} className={inputClass}>
              <option value="">{t("all")}</option>
              <option value="active">{t("active")}</option>
              <option value="attention">{t("attention")}</option>
              <option value="complete">{t("complete")}</option>
            </select>
          </label>
        </>
      )}
      <button type="submit" className="inline-flex min-h-11 items-center justify-center gap-2 rounded-control bg-fg px-4 text-sm font-semibold text-bg">
        <Search className="size-4" aria-hidden />
        {t("apply")}
      </button>
      {search.filtered || search.invalid || search.page > 1 ? (
        <Link href={search.section === "offers" ? "/offers?show=" + search.show : "/imports"} scroll={false} className={linkClass}>
          {t("reset")}
        </Link>
      ) : null}
    </Form>
  );
}

export function HistoryPager({ search, total, next, empty, firstCreated }: {
  search: HistorySearch;
  total: number;
  next?: string | null;
  empty: boolean;
  firstCreated?: string;
}) {
  const t = useTranslations("historySearch");
  const past = search.page > 1 && empty;
  const pages = Math.max(1, Math.ceil(total / search.limit));
  return (
    <nav aria-label={t("pages")} className="flex min-w-0 flex-wrap items-center gap-2 text-sm">
      <p role="status" className="min-w-0 flex-1 basis-40 text-muted">
        {past ? t("stale") : !total ? t("empty") : t("results", { total, page: search.page, pages })}
        {search.invalid ? " " + t("invalid") : null}
      </p>
      {past || search.invalid || search.through ? (
        <Link className={linkClass} href={search.href(1, undefined, undefined, null)} scroll={false}>
          {t(search.through && !past && !search.invalid ? "latest" : "first")}
        </Link>
      ) : null}
      {!past && search.page > 1 ? (
        <Link className={linkClass} href={search.href(search.page - 1)} scroll={false} rel="prev">
          <ChevronLeft className="size-4 rtl:rotate-180" aria-hidden />
          {t("previous")}
        </Link>
      ) : null}
      {next && !past ? (
        <Link className={linkClass} href={search.href(search.page + 1, undefined, undefined, firstCreated)} scroll={false} rel="next">
          {t("next")}
          <ChevronRight className="size-4 rtl:rotate-180" aria-hidden />
        </Link>
      ) : null}
    </nav>
  );
}
