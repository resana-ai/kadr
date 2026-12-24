"use client";

import { PlatformIcon } from "@resana/ui/platform-icon";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { formatNumber, relativeTime } from "@resana/ui/jalali";
import { ExternalLink, Rss, TriangleAlert } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { CopyButton } from "@/components/copy-button";
import { ChannelIcon } from "@/components/jobs/channel-icon";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import type { FeedOverview } from "@/lib/types";
import { useSave } from "./use-save";

type Read = { reads: number; last_read_at: string | null; last_agent: string | null };

function ReadLine({ read, jobs }: { read: Read; jobs: number }) {
  const t = useTranslations("settings.feeds");
  const locale = useLocale() as "fa" | "en";
  const agent = (read.last_agent ?? "").split(/[\s(;]/)[0]?.slice(0, 40) ?? "";
  return (
    <p className="flex flex-wrap items-center gap-x-2 gap-y-0.5 text-xs text-muted">
      <span>{t("jobs", { count: jobs })}</span>
      <span aria-hidden>·</span>
      {read.last_read_at ? (
        <span>
          {agent ? t("read", { when: relativeTime(read.last_read_at, locale), agent }) : t("readNoAgent", { when: relativeTime(read.last_read_at, locale) })}
          {read.reads > 1 ? ` · ${t("reads", { count: formatNumber(read.reads, locale) })}` : ""}
        </span>
      ) : (
        <span>{t("neverRead")}</span>
      )}
    </p>
  );
}

function Address({ url }: { url: string }) {
  const t = useTranslations("settings.feeds");
  return (
    <div className="flex min-w-0 items-center gap-1">
      <code dir="ltr" className="min-w-0 flex-1 truncate rounded-lg bg-surface-2 px-2.5 py-1.5 font-mono text-xs">
        {url}
      </code>
      <CopyButton value={url} label={t("copy")} />
      <a
        href={`${url}?preview=true`}
        target="_blank"
        rel="noreferrer"
        className="inline-flex shrink-0 items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-muted transition-colors hover:bg-fg/5 hover:text-fg"
      >
        <ExternalLink className="size-3.5" aria-hidden />
        {t("preview")}
      </a>
    </div>
  );
}

export function FeedsSettings({ overview, canEdit }: { overview: FeedOverview; canEdit: boolean }) {
  const t = useTranslations("settings.feeds");
  const s = useTranslations("settings");
  const router = useRouter();
  const { busy, run } = useSave();
  const [companyId, setCompanyId] = useState(overview.settings.linkedin_company_id ?? "");
  const [email, setEmail] = useState(overview.settings.poster_email ?? "");
  const boards = overview.boards ?? [];
  const linkedin = boards.find((b) => b.board === "linkedin");

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const saved = await run(() =>
      api("/v1/settings", { method: "PATCH", body: { job_feeds: { linkedin_company_id: companyId.trim() || null, poster_email: email.trim() || null } } }),
    );
    if (saved) router.refresh();
  }

  if (!overview.available) {
    return (
      <Card>
        <CardHeader title={s("sections.feeds")} description={t("hint")} />
        <CardBody className="flex flex-col items-start gap-3">
          <p className="font-semibold">{t("unavailableTitle")}</p>
          <p className="text-sm text-muted">{t("unavailableBody")}</p>
          <Link href="/careers-builder" className="text-sm font-semibold text-accent hover:underline">
            {t("openBuilder")}
          </Link>
        </CardBody>
      </Card>
    );
  }

  return (
    <div className="flex flex-col gap-5">
      <Card>
        <CardHeader title={s("sections.feeds")} description={t("hint")} />
        <CardBody className="flex flex-col gap-5">
          <ol className="grid gap-3 text-sm sm:grid-cols-3">
            {(["one", "two", "three"] as const).map((step, index) => (
              <li key={step} className="flex items-start gap-2.5 rounded-xl bg-surface-2 p-3">
                <span className="grid size-6 shrink-0 place-items-center rounded-full bg-accent/10 text-xs font-bold tabular-nums text-accent">{index + 1}</span>
                <span className="text-muted">{t(`steps.${step}`)}</span>
              </li>
            ))}
          </ol>
          <ul className="divide-y divide-line rounded-xl border border-line">
            {boards.map((board) => (
              <li key={board.board} className="flex flex-col gap-2 p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-fg/5 text-muted">
                    <ChannelIcon channel={board.board} />
                  </span>
                  <span className="font-semibold">{board.label}</span>
                  <Badge tone="neutral">{t(`formats.${board.format}`)}</Badge>
                  {board.needs.length ? (
                    <Badge tone="copper" className="inline-flex items-center gap-1">
                      <TriangleAlert className="size-3" aria-hidden />
                      {t("incomplete")}
                    </Badge>
                  ) : null}
                </div>
                <Address url={board.url} />
                <ReadLine read={board} jobs={board.jobs} />
                {board.skipped.length ? (
                  <div className="rounded-lg bg-copper/5 p-3 text-xs">
                    <p className="font-semibold">{t("skippedTitle")}</p>
                    <ul className="mt-1 flex flex-col gap-0.5 text-muted">
                      {board.skipped.map((job) => (
                        <li key={job.job_id}>
                          <Link href={`/jobs/${job.job_id}/edit`} className="font-medium text-fg hover:underline">
                            {job.title}
                          </Link>
                          {" — "}
                          {job.problems.map((problem) => (t.has(`problems.${problem}`) ? t(`problems.${problem}`) : problem)).join(", ")}
                        </li>
                      ))}
                    </ul>
                  </div>
                ) : null}
              </li>
            ))}
            {overview.rss ? (
              <li className="flex flex-col gap-2 p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-fg/5 text-muted">
                    <Rss className="size-4" strokeWidth={1.75} aria-hidden />
                  </span>
                  <span className="font-semibold">{t("rssTitle")}</span>
                  <Badge tone="neutral">RSS</Badge>
                </div>
                <p className="text-xs text-muted">{t("rssHint")}</p>
                <Address url={overview.rss.url} />
                <ReadLine read={overview.rss} jobs={overview.rss.jobs} />
              </li>
            ) : null}
          </ul>
        </CardBody>
      </Card>

      <Card>
        <CardHeader title={t("linkedinTitle")} description={t("linkedinHint")} icon={<PlatformIcon name="linkedin" size={28} />} />
        <CardBody>
          <form onSubmit={save} className="flex flex-col gap-4">
            {linkedin?.needs.length ? (
              <ul role="status" className="flex flex-col gap-1 rounded-xl bg-copper/5 p-3 text-sm">
                {linkedin.needs.map((need) => (
                  <li key={need} className="flex items-center gap-2">
                    <TriangleAlert className="size-4 shrink-0 text-copper-700 dark:text-copper" aria-hidden />
                    {t(`needs.${need}`)}
                  </li>
                ))}
              </ul>
            ) : null}
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label={t("companyId")} hint={t("companyIdHint")}>
                {(p) => <Input {...p} dir="ltr" inputMode="numeric" pattern="[0-9]*" maxLength={20} value={companyId} disabled={!canEdit} onChange={(e) => setCompanyId(e.target.value)} />}
              </Field>
              <Field label={t("posterEmail")} hint={t("posterEmailHint")}>
                {(p) => <Input {...p} dir="ltr" type="email" maxLength={254} value={email} disabled={!canEdit} onChange={(e) => setEmail(e.target.value)} />}
              </Field>
            </div>
            {canEdit ? (
              <div>
                <Button type="submit" variant="primary" loading={busy}>
                  {s("save")}
                </Button>
              </div>
            ) : (
              <p className="text-xs text-muted">{s("adminOnly")}</p>
            )}
          </form>
        </CardBody>
      </Card>
    </div>
  );
}
