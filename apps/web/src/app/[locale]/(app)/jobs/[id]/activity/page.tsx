import { Badge } from "@resana/ui/badge";
import { Card, CardHeader } from "@resana/ui/card";
import { EmptyState, Skeleton } from "@resana/ui/feedback";
import { formatDateTime, relativeTime } from "@resana/ui/jalali";
import { Activity, Bot, Cog, UserRound } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { Suspense } from "react";
import { Link } from "@/i18n/navigation";
import { apiGet } from "@/lib/api/server";

interface JobActivity {
  id: string;
  kind: string;
  at: string;
  actor: { type: string; id: string | null; name: string | null };
  application_id: string | null;
  meta: Record<string, unknown>;
}

const GROUPS: Record<string, "violet" | "sky" | "copper" | "success" | "danger" | "neutral"> = {
  job: "violet",
  application: "sky",
  interview: "copper",
  offer: "success",
  publication: "neutral",
};

function dayKey(at: string, locale: "fa" | "en"): string {
  return new Intl.DateTimeFormat(locale === "fa" ? "fa-IR-u-ca-persian" : "en-GB", { dateStyle: "full" }).format(new Date(at));
}

async function Feed({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ cursor?: string }> }) {
  const [{ id }, { cursor }] = await Promise.all([params, searchParams]);
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("jobActivity");
  const kinds = await getTranslations("application.activity");
  const page = await apiGet<{ items: JobActivity[]; next_cursor: string | null }>(`/v1/jobs/${id}/activity?limit=60${cursor ? `&cursor=${encodeURIComponent(cursor)}` : ""}`);
  const days = new Map<string, JobActivity[]>();
  for (const item of page.items) {
    const key = dayKey(item.at, locale);
    days.set(key, [...(days.get(key) ?? []), item]);
  }
  const describe = (kind: string) => (t.has(`kinds.${kind}`) ? t(`kinds.${kind}`) : kinds.has(kind) ? kinds(kind) : kind.replaceAll(/[._]/g, " "));
  return (
    <Card className="max-w-4xl">
      <CardHeader title={t("title")} description={t("description")} icon={<Activity className="size-5" strokeWidth={1.75} aria-hidden />} />
      {page.items.length === 0 ? (
        <EmptyState art="calendar" title={t("empty")} className="py-12" />
      ) : (
        <div className="flex flex-col gap-6 px-5 py-5">
          {[...days.entries()].map(([day, items]) => (
            <section key={day} aria-label={day}>
              <h3 className="sticky top-0 z-[1] mb-3 bg-surface/90 py-1 text-xs font-bold uppercase tracking-wide text-muted backdrop-blur">{day}</h3>
              <ol className="relative flex flex-col gap-4 border-s border-line ps-6">
                {items.map((a) => {
                  const group = a.kind.split(".")[0] ?? "";
                  const ActorIcon = a.actor.type === "agent" ? Bot : a.actor.type === "user" ? UserRound : Cog;
                  return (
                    <li key={a.id} className="relative">
                      <span aria-hidden className="absolute -start-[2.05rem] top-0.5 grid size-6 place-items-center rounded-full bg-surface ring-1 ring-line">
                        <ActorIcon className="size-3.5 text-muted" strokeWidth={1.75} />
                      </span>
                      <div className="flex flex-wrap items-center gap-2">
                        <Badge tone={GROUPS[group] ?? "neutral"}>{t.has(`groups.${group}`) ? t(`groups.${group}`) : group}</Badge>
                        <span className="text-sm font-medium">{describe(a.kind)}</span>
                        {a.application_id ? (
                          <Link href={`/jobs/${id}/pipeline?app=${a.application_id}`} className="text-xs font-semibold text-accent hover:underline">
                            {t("open")}
                          </Link>
                        ) : null}
                      </div>
                      <p className="mt-0.5 text-xs text-muted">
                        {a.actor.name ?? (a.actor.type === "agent" ? t("agent") : a.actor.type === "candidate" ? t("candidate") : t("system"))}
                        {" · "}
                        <time dateTime={a.at} title={formatDateTime(a.at, locale)}>
                          {relativeTime(a.at, locale)}
                        </time>
                      </p>
                    </li>
                  );
                })}
              </ol>
            </section>
          ))}
          {page.next_cursor ? (
            <Link href={`/jobs/${id}/activity?cursor=${encodeURIComponent(page.next_cursor)}`} className="self-center text-sm font-semibold text-accent hover:underline">
              {t("older")}
            </Link>
          ) : null}
        </div>
      )}
    </Card>
  );
}

export default function JobActivityPage({ params, searchParams }: { params: Promise<{ id: string }>; searchParams: Promise<{ cursor?: string }> }) {
  return (
    <Suspense fallback={<Skeleton className="h-[32rem] max-w-4xl rounded-card" />}>
      <Feed params={params} searchParams={searchParams} />
    </Suspense>
  );
}
