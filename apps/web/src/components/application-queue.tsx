import { WorkPlan } from "@/components/work-plan";
import { applicationPlan } from "@/lib/work-plan";
import {
  ArrowLeft,
  ArrowLeftRight,
  BriefcaseBusiness,
  CalendarClock,
  CheckCheck,
  CircleAlert,
  Clock3,
  Inbox,
  Search,
} from "lucide-react";
import { connection } from "next/server";
import { getLocale, getTranslations } from "next-intl/server";
import { platformLabel, platformOf } from "@resana/ui/platform-icon";
import { apiGet, apiTry } from "@/lib/api/server";
import type { Card, Page } from "@/lib/types";
import { Link } from "@/i18n/navigation";

import {
  type InboxFilters as Filters,
  inboxOffset,
  inboxPageSize,
  keys,
  options,
  refine,
} from "@/lib/inbox-filters";

const sets = [
  ["recent", Inbox, "All applications", "همه درخواست‌ها"],
  ["transfer", ArrowLeftRight, "Transfers", "معرفی‌های رسیده"],
  ["review", CircleAlert, "Needs review", "نیاز به بررسی"],
  ["stale", Clock3, "Quiet for 7 days", "۷ روز بی‌تغییر"],
] as const;

interface SourceNames {
  (key: string): string;
  has(key: string): boolean;
}

const partners: Record<string, readonly [fa: string, en: string]> = {
  fori: ["فوری", "Fori"],
  ahanroba: ["آهنربا", "Ahanroba"],
  moaref: ["معرف", "Moaref"],
};

function source(card: Card, names: SourceNames, locale: "fa" | "en") {
  const partner = partners[card.source.channel?.toLowerCase() ?? ""];
  if (partner) return partner[locale === "fa" ? 0 : 1];
  const platform = platformOf(card.source.channel?.split(":").at(-1));
  if (platform) return platformLabel(platform, locale);
  return names.has(card.source.type) ? names(card.source.type) : card.source.type.replaceAll("_", " ");
}

export async function ApplicationQueue({
  filters = {},
  preview = false,
}: {
  filters?: Filters;
  preview?: boolean;
}) {
  await connection();
  const fa = (await getLocale()) === "fa";
  const names = await getTranslations("pipeline.sources");
  const q = typeof filters.q === "string" ? filters.q.trim().slice(0, 100) : "";
  const extra = refine(preview ? {} : filters);
  const active = preview
    ? "transfer"
    : (sets.find(([id]) => id === filters.view)?.[0] ?? "recent");
  const offset = preview ? 0 : inboxOffset(filters.cursor);
  const query = new URLSearchParams({ limit: preview ? "3" : String(inboxPageSize) });
  if (active === "transfer") query.set("source", "transfer");
  if (active === "review") query.set("needs_review", "true");
  if (active === "stale") query.set("stale_days", "7");
  if (q) query.set("q", q);
  extra.forEach((value, key) => query.set(key, value));
  if (offset) query.set("cursor", String(offset));
  const path = "/v1/applications?" + query.toString();
  const page = preview
    ? await apiTry<Page<Card>>(path)
    : await apiGet<Page<Card>>(path);
  if (!page || (preview && !page.items.length)) return null;
  const pageNumber = Math.floor(offset / inboxPageSize) + 1;
  const pageCount = Math.ceil((page.total ?? 0) / inboxPageSize);
  function route(view: string, cursor?: string) {
    const url = new URLSearchParams(extra);
    url.set("view", view);
    if (q) url.set("q", q);
    if (cursor) url.set("cursor", cursor);
    return "/applications?" + url.toString();
  }
  return (
    <section className="inbox-pane">
      {preview ? (
        <header>
          <h2>
            <ArrowLeftRight />
            {fa ? "جدیدترین معرفی‌ها" : "New referrals"}
          </h2>
          <Link href={route("transfer")}>
            {fa ? "همه معرفی‌ها" : "All transfers"}
            <ArrowLeft className="ltr:rotate-180" />
          </Link>
        </header>
      ) : (
        <>
          <nav aria-label={fa ? "فیلتر درخواست‌ها" : "Application filters"}>
            {sets.map(([id, Icon, en, label]) => (
              <Link
                key={id}
                href={route(id)}
                aria-current={id === active ? "page" : undefined}
              >
                <Icon />
                {fa ? label : en}
              </Link>
            ))}
          </nav>
          <form id="inbox-search" method="get" key={`search:${path}`}>
            <Search aria-hidden />
            <input type="hidden" name="view" value={active} />
            <input
              key={q}
              aria-describedby="inbox-search-scope"
              type="search"
              name="q"
              defaultValue={q}
              maxLength={100}
              aria-label={fa ? "نام کاندید" : "Candidate name"}
              placeholder={fa ? "جست‌وجوی کاندید…" : "Search candidates…"}
            />

            <button type="submit">{fa ? "جست‌وجو" : "Search"}</button>
          </form>
          <p id="inbox-search-scope" className="text-xs text-muted">
            {fa
              ? "جست‌وجو شامل نام‌های پنهان در بررسی بی‌نام نمی‌شود."
              : "Name search excludes applicants whose identity is hidden from you."}
          </p>
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3 text-sm">
            <p role="status" className="text-muted tabular-nums">
              {(page.total ?? page.items.length).toLocaleString(fa ? "fa" : "en")}{" "}
              {fa ? "درخواست" : page.total === 1 ? "application" : "applications"}
            </p>
            <Link className="underline underline-offset-4" href="/applications">
              {fa ? "پاک کردن همه‌ی فیلترها" : "Reset all filters"}
            </Link>
          </div>
          <fieldset
            key={extra.toString()}
            className="mb-5 grid grid-cols-2 gap-3 lg:grid-cols-4"
          >
            <legend className="sr-only">
              {fa ? "فیلترهای بیشتر" : "Additional filters"}
            </legend>
            {keys.map((key, i) => (
              <label
                key={key}
                className="grid min-w-0 gap-1 text-xs text-muted"
              >
                {
                  (fa
                    ? ["مرحله", "وضعیت درخواست", "نتیجه‌ی غربالگری"]
                    : [
                        "Pipeline stage",
                        "Application status",
                        "Assessment band",
                      ])[i]
                }
                <select
                  form="inbox-search"
                  name={key}
                  defaultValue={extra.get(key) ?? ""}
                  className="h-10 min-w-0 rounded-lg border border-line bg-surface px-2 text-sm text-fg"
                >
                  <option value="">{fa ? "همه" : "Any"}</option>
                  {options[key].map(([id, en, ir]) => (
                    <option key={id} value={id}>
                      {fa ? ir : en}
                    </option>
                  ))}
                </select>
              </label>
            ))}
            <label className="grid min-w-0 gap-1 text-xs text-muted">
              {fa ? "برچسب" : "Exact tag"}
              <input
                name="tag"
                maxLength={60}
                form="inbox-search"
                defaultValue={extra.get("tag") ?? ""}
                className="h-10 min-w-0 rounded-lg border border-line bg-surface px-3 text-sm text-fg"
              />
            </label>
            <button
              form="inbox-search"
              type="submit"
              className="justify-self-start btn-primary rounded-lg px-4 py-2 text-sm font-medium"
            >
              {fa ? "اعمال فیلترها" : "Apply filters"}
            </button>
          </fieldset>
          <WorkPlan
            key={path}
            heading={["Follow-up list", "فهرست پیگیری"]}
            context={[
              "Active applications on this page. Missed deadlines, review flags and seven days in a stage come first.",
              "درخواست‌های فعال همین صفحه. آن‌هایی که دیر شده‌اند، بررسی لازم دارند یا هفت روز در یک مرحله مانده‌اند، بالاتر می‌آیند.",
            ]}
            persian={fa}
            items={applicationPlan(page.items)}
          />
        </>
      )}
      {page.items.length === 0 ? (
        <div className="queue-empty">
          <CheckCheck />
          {fa
            ? "درخواستی با این فیلترها نیست."
            : "No applications match these filters."}
        </div>
      ) : (
        <ul className="inbox-results">
          {page.items.map((card) => (
            <li key={card.id}>
              <Link href={"/jobs/" + card.job_id + "/pipeline?app=" + card.id}>
                <span className="queue-person">
                  <strong aria-hidden>{card.display_name.slice(0, 1)}</strong>
                  <bdi>{card.display_name}</bdi>
                </span>
                <span>
                  <BriefcaseBusiness />
                  {card.job_title}
                </span>
                <span className="queue-source">
                  <ArrowLeftRight />
                  {source(card, names, fa ? "fa" : "en")}
                </span>
                <span className={card.sla_breached ? "text-red-500" : ""}>
                  <CalendarClock />
                  {new Intl.DateTimeFormat(fa ? "fa-IR" : "en-GB", {
                    month: "short",
                    timeZone: "Asia/Tehran",
                    day: "numeric",
                  }).format(new Date(card.applied_at))}
                </span>
                <ArrowLeft className="ltr:rotate-180" />
              </Link>
            </li>
          ))}
        </ul>
      )}
      {!preview && (
        <footer>
          {offset > inboxPageSize && (
            <Link href={route(active)}>{fa ? "صفحه اول" : "First page"}</Link>
          )}
          {offset > 0 && (
            <Link href={route(active, offset > inboxPageSize ? String(offset - inboxPageSize) : undefined)}>
              <ArrowLeft className="rtl:rotate-180" />
              {fa ? "صفحه قبل" : "Previous page"}
            </Link>
          )}
          {pageCount > 1 && pageNumber <= pageCount && (
            <span className="tabular-nums text-muted">
              {fa
                ? `صفحه ${pageNumber.toLocaleString("fa")} از ${pageCount.toLocaleString("fa")}`
                : `Page ${pageNumber.toLocaleString("en")} of ${pageCount.toLocaleString("en")}`}
            </span>
          )}
          {page.next_cursor && (
            <Link href={route(active, page.next_cursor)}>
              {fa ? "صفحه بعد" : "Next page"}
              <ArrowLeft className="ltr:rotate-180" />
            </Link>
          )}
        </footer>
      )}
    </section>
  );
}
