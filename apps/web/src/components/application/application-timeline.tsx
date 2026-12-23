"use client";

import { Button } from "@resana/ui/button";
import { formatDateTime } from "@resana/ui/jalali";
import { useQuery } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, ArrowUpToLine, CalendarClock, ClipboardCheck, ExternalLink, MessagesSquare, RefreshCw } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import type { ActivityItem, Page } from "@/lib/types";

type SharedUpdate = {
  id: string;
  product: "vaght" | "sohbat" | "tavan";
  kind: string;
  at: string;
  revision?: number | null;
  review: boolean;
};

function LatestUpdates({ updates, applicationId }: { updates: SharedUpdate[]; applicationId: string }) {
  const t = useTranslations("application");
  const locale = useLocale() as "fa" | "en";
  const active = useRef<AbortController | null>(null);
  const [checking, setChecking] = useState("");
  const [failed, setFailed] = useState("");
  useEffect(() => () => active.current?.abort(), []);

  async function review(entry: SharedUpdate) {
    if (active.current || !entry.review || entry.product === "vaght") return;
    const controller = new AbortController();
    active.current = controller;
    setChecking(entry.id);
    setFailed("");
    try {
      const result = await api<{ destination: string }>(
        `/v1/applications/${encodeURIComponent(applicationId)}/shared/${encodeURIComponent(entry.id)}/review`,
        { signal: controller.signal, headers: { "Accept-Language": locale } },
      );
      if (controller.signal.aborted) return;
      const url = new URL(result.destination);
      const safe = url.protocol === "https:" ||
        (url.protocol === "http:" && ["localhost", "127.0.0.1", "[::1]"].includes(url.hostname));
      const prefix = entry.product === "sohbat" ? "sessions/ses_" : "attempts/att_";
      if (!safe || !url.pathname.startsWith(`${locale === "en" ? "/en" : ""}/org/${prefix}`) ||
          url.searchParams.get("kadr_application") !== applicationId) throw new Error("Invalid report destination");
      window.location.assign(url.href);
    } catch {
      if (!controller.signal.aborted) setFailed(entry.id);
    } finally {
      active.current = null;
      if (!controller.signal.aborted) setChecking("");
    }
  }
  return (
    <section aria-label={t("shared.title")} className="divide-y divide-line rounded-xl border border-line px-4">
      <h5 className="py-3 text-sm font-semibold">{t("shared.title")}</h5>
      {updates.map((entry) => {
        const Icon = { vaght: CalendarClock, tavan: ClipboardCheck, sohbat: MessagesSquare }[entry.product];
        return (
          <div key={entry.id} className="flex flex-wrap items-center gap-3 py-3">
            <Icon className="size-4 shrink-0 text-muted" aria-hidden />
            <div className="min-w-0 flex-1 basis-40 text-sm">
              <p>{t(`activity.${entry.kind}`)}</p>
              <p className="text-xs text-muted">
                <time dateTime={entry.at}>{formatDateTime(entry.at, locale)}</time>
                {entry.revision ? <> · {t("shared.revision", { revision: entry.revision })}</> : null}
              </p>
            </div>
            {entry.review && entry.product !== "vaght" ? (
              <Button size="sm" variant="ghost" disabled={!!checking} onClick={() => void review(entry)}
                icon={<ExternalLink className="size-4" aria-hidden />}>
                {checking === entry.id ? t("shared.checking") : t(`shared.${entry.product}`)}
              </Button>
            ) : null}
            {failed === entry.id ? <p role="alert" className="w-full text-sm">{t("shared.failed")}</p> : null}
          </div>
        );
      })}
      {updates.some((item) => item.review) ? <p className="py-3 text-xs text-muted">{t("shared.privacy")}</p> : null}
    </section>
  );
}

export function ApplicationTimeline({ applicationId, refresh }: { applicationId: string; refresh: number }) {
  return <TimelinePages key={`${applicationId}:${refresh}`} applicationId={applicationId} />;
}

function TimelinePages({ applicationId }: { applicationId: string }) {
  const t = useTranslations("application");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const start = useRef<HTMLElement>(null);
  const [cursors, setCursors] = useState<string[]>([]);
  const cursor = cursors.at(-1);
  const activity = useQuery({
    queryKey: ["activity", applicationId, cursor],
    queryFn: ({ signal }) => {
      const params = new URLSearchParams({ limit: "50" });
      if (cursor) params.set("cursor", cursor);
      return api<Page<ActivityItem> & { shared?: SharedUpdate[] }>(`/v1/applications/${applicationId}/activity?${params}`, { signal });
    },
    gcTime: 0,
    refetchOnMount: "always",
    retry: false,
  });
  const unavailable = activity.error instanceof ApiError && [401, 403, 404].includes(activity.error.status);
  const page = activity.isSuccess && !activity.isFetching ? activity.data : undefined;
  const next = page?.next_cursor;

  function navigate(to: string[]) {
    setCursors(to);
    start.current?.focus({ preventScroll: true });
    start.current?.scrollIntoView?.({ block: "start" });
  }

  const controls = (
    <div className="flex flex-wrap items-center gap-2 text-xs text-muted">
      <span className="me-auto">{t("timeline.page", { page: cursors.length + 1 })}</span>
      {cursor ? (
        <Button size="sm" onClick={() => navigate(cursors.slice(0, -1))}
          icon={<ArrowUp className="size-4" aria-hidden />}>
          {t("timeline.newer")}
        </Button>
      ) : null}
      {next && !cursors.includes(next) ? (
        <Button size="sm" onClick={() => navigate([...cursors, next])}
          icon={<ArrowDown className="size-4" aria-hidden />}>
          {t("timeline.older")}
        </Button>
      ) : null}
    </div>
  );

  return (
    <section ref={start} tabIndex={-1} aria-label={t("tabs.timeline")}
      className="flex scroll-mt-20 flex-col gap-4 focus:outline-none">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h4 className="font-bold">{t("tabs.timeline")}</h4>
        {cursor && !unavailable && (cursors.length > 1 || !page) ? (
          <Button size="sm" variant="ghost" onClick={() => navigate([])}
            icon={<ArrowUpToLine className="size-4" aria-hidden />}>
            {t("timeline.latest")}
          </Button>
        ) : page ? (
          <Button size="sm" variant="ghost" onClick={() => void activity.refetch()}
            icon={<RefreshCw className="size-4" aria-hidden />}>
            {t("timeline.refresh")}
          </Button>
        ) : null}
      </div>
      <p role="status" className={activity.isFetching ? "text-sm text-muted" : "sr-only"}>
        {activity.isFetching ? common("loading") : page ? t("timeline.page", { page: cursors.length + 1 }) : null}
      </p>
      {activity.isError && !activity.isFetching ? (
        <div role="alert" className="flex flex-wrap items-center justify-between gap-2 text-sm">
          {t(unavailable ? "timeline.unavailable" : "timeline.loadFailed")}
          <Button size="sm" onClick={() => void activity.refetch()}>{common("retry")}</Button>
        </div>
      ) : null}
      {page?.shared?.length ? <LatestUpdates updates={page.shared} applicationId={applicationId} /> : null}
      {page && (cursor || next) ? controls : null}
      {page?.items.length === 0 ? <p className="text-sm text-muted">{t(cursor ? "timeline.emptyPage" : "timeline.empty")}</p> : null}
      {page?.items.length ? (
        <ol className="relative flex flex-col gap-4 border-s border-line ps-5">
          {page.items.map((a) => (
            <li key={a.id} className="relative">
              <span aria-hidden className="absolute -start-[1.6rem] top-1.5 size-2.5 rounded-full bg-violet ring-4 ring-surface" />
              <p className="text-sm font-medium">{t.has(`activity.${a.kind}`) ? t(`activity.${a.kind}`) : a.kind}</p>
              <p className="text-xs text-muted">
                {a.actor?.name ?? (a.actor?.type === "candidate" ? t("candidate") : a.actor?.type === "service" ? t("system") : a.actor?.id ?? "")}
                {" · "}
                <time dateTime={a.at}>{formatDateTime(a.at, locale)}</time>
              </p>
            </li>
          ))}
        </ol>
      ) : null}
      {page && page.items.length > 10 && (cursor || next) ? controls : null}
    </section>
  );
}
