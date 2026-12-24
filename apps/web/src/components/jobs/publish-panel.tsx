"use client";

import { SectionTitle } from "@resana/ui/section-title";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { formatDateTime, formatNumber, relativeTime } from "@resana/ui/jalali";
import { useToast } from "@resana/ui/toast";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bot,
  CalendarClock,
  Check,
  ClipboardList,
  ExternalLink,
  Globe,
  Handshake,
  Lock,
  type LucideIcon,
  MonitorSmartphone,
  RefreshCw,
  Rocket,
  Rss,
  ScanSearch,
  Send,
  Settings2,
  Trash2,
  TriangleAlert,
  Users,
  X,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { PublicationBadge } from "@/components/chips";
import { CopyButton } from "@/components/copy-button";
import { ScheduleField } from "@/components/schedule-field";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import type { Channel, CompanionTask, JobCompanion, Publication } from "@/lib/types";
import { ChannelIcon } from "./channel-icon";

const isBoard = (c: Channel) => c.kind === "job_board" && c.mode !== "api";

const GROUPS: { key: string; icon: LucideIcon; match: (c: Channel) => boolean }[] = [
  { key: "resana", icon: Globe, match: (c) => c.mode === "resana" || c.mode === "careers" },
  { key: "own", icon: Send, match: (c) => c.mode === "own_channel" },
  { key: "partner", icon: Handshake, match: (c) => c.mode === "api" },
  { key: "boards", icon: ClipboardList, match: isBoard },
];

type BoardMode = "companion" | "guided_manual" | "feed";

const OPEN_TASKS = ["queued", "claimed", "running", "attention"];

function TaskLine({ task, label }: { task: CompanionTask; label: string }) {
  const t = useTranslations("publish.companion");
  const waiting = task.status === "attention" || Boolean(task.attention);
  const text = task.attention
    ? t.has(`attention.${task.attention.code}`)
      ? t(`attention.${task.attention.code}`, { channel: label })
      : task.attention.message
    : task.status === "queued"
      ? t("queued", { kind: t(`kinds.${task.kind}`) })
      : task.progress
        ? t("working", { kind: t(`kinds.${task.kind}`), note: task.progress })
        : t("started", { kind: t(`kinds.${task.kind}`) });
  return (
    <p
      role="status"
      className={cn(
        "flex items-start gap-1.5 rounded-lg px-2 py-1.5 text-xs",
        waiting ? "bg-copper/10 text-copper-700 dark:text-copper" : "bg-fg/5 text-muted",
      )}
    >
      {waiting ? <TriangleAlert className="mt-px size-3.5 shrink-0" aria-hidden /> : <Bot className="mt-px size-3.5 shrink-0" aria-hidden />}
      <span>{text}</span>
    </p>
  );
}

export function PublishPanel({
  jobId,
  jobStatus,
  approvalRequired,
  unresolvedFlags,
}: {
  jobId: string;
  jobStatus: string;
  approvalRequired: boolean;
  unresolvedFlags: number;
}) {
  const t = useTranslations("publish");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const client = useQueryClient();
  const [selected, setSelected] = useState<Record<string, boolean>>({});
  const [modes, setModes] = useState<Record<string, BoardMode>>({});
  const [schedule, setSchedule] = useState("");
  const [busy, setBusy] = useState(false);
  const [kit, setKit] = useState<Publication | null>(null);
  const [postedUrl, setPostedUrl] = useState("");

  const channels = useQuery({ queryKey: ["channels"], queryFn: () => api<{ items: Channel[] }>("/v1/channels") });
  const pubs = useQuery({
    queryKey: ["publications", jobId],
    queryFn: () => api<{ items: Publication[] }>(`/v1/jobs/${jobId}/publications`),
    refetchInterval: (q) => ((q.state.data?.items ?? []).some((p) => ["queued", "publishing"].includes(p.status)) ? 2000 : false),
  });
  const served = channels.data?.items.some((c) => c.companion_served === true) ?? false;
  const automatic = (pubs.data?.items ?? []).filter((p) => served && p.mode === "companion");
  const settling = automatic.some((p) => ["queued", "publishing"].includes(p.status));
  const browser = useQuery({
    queryKey: ["companion", jobId],
    queryFn: () => api<JobCompanion>(`/v1/jobs/${jobId}/companion`),
    enabled: automatic.length > 0,
    refetchInterval: (q) => (settling || (q.state.data?.tasks ?? []).some((task) => OPEN_TASKS.includes(task.status)) ? 3000 : 20_000),
  });

  const live = new Map((pubs.data?.items ?? []).filter((p) => p.status !== "removed").map((p) => [p.channel, p]));
  const chosen = Object.entries(selected).filter(([, v]) => v).map(([k]) => k);
  const catalog = channels.data?.items ?? [];

  async function publish() {
    setBusy(true);
    const when = schedule ? new Date(`${schedule}:00+03:30`).toISOString() : null;
    const body = {
      channels: chosen.map((channel) => {
        const entry = catalog.find((c) => c.channel === channel);
        return {
          channel: entry?.mode === "own_channel" ? "own_channel" : channel,
          connection_id: entry?.connection_id ?? null,
          mode: (entry?.feed ? modes[channel] : undefined) ?? entry?.mode ?? null,
          scheduled_at: when,
        };
      }),
      scheduled_at: when,
    };
    try {
      if (approvalRequired) {
        await api(`/v1/jobs/${jobId}/submit`, { body });
        toast.push({ tone: "success", title: t("submitted"), description: t("submittedBody") });
      } else {
        await api(`/v1/jobs/${jobId}/publications`, { body });
        toast.push({ tone: "success", title: when ? t("scheduled") : t("published") });
      }
      setSelected({});
      await client.invalidateQueries({ queryKey: ["publications", jobId] });
    } catch (error) {
      const e = error instanceof ApiError ? error : null;
      const description =
        e?.code === "KADR_UNRESOLVED_INCLUSIVE_FLAGS"
          ? t("errors.flags")
          : e?.code === "KADR_PLAN_LIMIT_REACHED"
            ? t("errors.plan")
            : e?.code === "KADR_CHANNEL_UNAVAILABLE"
              ? t(e.problem.reason === "published_in_other_mode" ? "errors.otherMode" : "errors.channel")
              : e?.message;
      toast.push({ tone: "error", title: t("failed"), description, duration: 8000 });
    } finally {
      setBusy(false);
    }
  }

  async function action(pub: Publication, kind: "retry" | "remove" | "posted" | "sync" | "automatic") {
    try {
      if (kind === "retry") await api(`/v1/publications/${pub.id}/retry`, { body: {} });
      if (kind === "remove") await api(`/v1/publications/${pub.id}`, { method: "DELETE" });
      if (kind === "posted") {
        await api(`/v1/publications/${pub.id}/mark-posted`, { body: { url: postedUrl } });
        setKit(null);
        setPostedUrl("");
      }
      if (kind === "sync") {
        await api(`/v1/publications/${pub.id}/sync`, { body: {} });
        toast.push({ tone: "success", title: t("companion.syncQueued", { channel: pub.label }) });
      }
      if (kind === "automatic") {
        await api(`/v1/publications/${pub.id}`, { method: "DELETE" });
        await api(`/v1/jobs/${jobId}/publications`, { body: { channels: [{ channel: pub.channel, mode: "companion" }] } });
        toast.push({ tone: "success", title: t("companion.switched", { channel: pub.label }) });
      }
      await client.invalidateQueries({ queryKey: ["publications", jobId] });
      await client.invalidateQueries({ queryKey: ["companion", jobId] });
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    }
  }

  const closed = ["closed", "filled", "archived"].includes(jobStatus);
  const feedRead = (channel: string) => catalog.find((c) => c.channel === channel)?.feed?.last_read_at ?? null;
  const browsers = catalog.find(isBoard)?.companion ?? null;
  const tasksFor = (pub: Publication) => (browser.data?.tasks ?? []).filter((task) => task.publication_id === pub.id && OPEN_TASKS.includes(task.status));

  return (
    <div className="grid gap-6 xl:grid-cols-[1fr_24rem]">
      <div className="flex flex-col gap-6">
        {unresolvedFlags > 0 ? (
          <div role="alert" className="flex items-center justify-between gap-3 rounded-card border border-copper/40 bg-copper/5 p-4 text-sm">
            <span>{t("flagsBlock", { count: unresolvedFlags })}</span>
            <Link href={`/jobs/${jobId}/edit`} className="font-semibold text-copper-700 hover:underline dark:text-copper">
              {t("fixFlags")}
            </Link>
          </div>
        ) : null}
        {GROUPS.map((group) => {
          const items = catalog.filter(group.match);
          if (!items.length) return null;
          return (
            <section key={group.key} aria-labelledby={`g-${group.key}`}>
              <SectionTitle id={`g-${group.key}`} className="mb-1 font-bold" icon={<group.icon aria-hidden />}>
                {t(`groups.${group.key}.title`)}
              </SectionTitle>
              <p className="mb-3 text-sm text-muted">{t(group.key === "boards" && !served ? "groups.boards.manualBody" : `groups.${group.key}.body`)}</p>
              {group.key === "boards" && served ? (
                <div
                  className={cn(
                    "mb-3 flex flex-wrap items-center justify-between gap-2 rounded-xl border px-3 py-2 text-sm",
                    browsers?.online ? "border-line bg-surface-2" : "border-copper/40 bg-copper/5",
                  )}
                >
                  <span className="flex items-center gap-2">
                    <MonitorSmartphone className="size-4 shrink-0 text-muted" aria-hidden />
                    {browsers === null
                      ? t("companion.unknown")
                      : browsers.devices === 0
                        ? t("companion.none")
                        : browsers.online
                          ? t("companion.online", { count: browsers.online })
                          : t("companion.offline", { count: browsers.devices })}
                  </span>
                  <Link href="/settings/companion" className="inline-flex items-center gap-1 text-xs font-semibold text-sky-700 hover:underline dark:text-sky">
                    <Settings2 className="size-3.5" aria-hidden />
                    {browsers?.devices ? t("companion.manage") : t("companion.pair")}
                  </Link>
                </div>
              ) : null}
              <ul className="grid gap-3 sm:grid-cols-2">
                {items.map((c) => {
                  const existing = live.get(c.channel);
                  const checked = Boolean(selected[c.channel]);
                  const disabled = !c.available || Boolean(existing) || closed;
                  const own: BoardMode = served ? "companion" : "guided_manual";
                  const mode: BoardMode = modes[c.channel] ?? own;
                  const choosing = checked && Boolean(c.feed) && isBoard(c);
                  return (
                    <li
                      key={c.channel}
                      className={cn(
                        "flex h-full flex-col rounded-xl border bg-surface transition-[border-color,box-shadow]",
                        checked ? "border-accent/50" : "border-line hover:border-ink-400/50",
                        disabled && "opacity-60 hover:border-line",
                      )}
                    >
                      <label className={cn("flex flex-1 cursor-pointer items-start gap-3 p-4", disabled && "cursor-not-allowed")}>
                        <input
                          type="checkbox"
                          className="mt-1 size-4 accent-sky-700"
                          checked={checked || Boolean(existing)}
                          disabled={disabled}
                          onChange={(e) => setSelected((s) => ({ ...s, [c.channel]: e.target.checked }))}
                        />
                        <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-fg/5 text-muted">
                          <ChannelIcon channel={c.provider ?? c.channel} size={24} />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className="flex items-center gap-2 font-semibold">
                            {c.label}
                            {existing ? <PublicationBadge status={existing.status} /> : null}
                          </span>
                          <span className="mt-0.5 block text-xs text-muted">
                            {!c.available ? (
                              <span className="inline-flex items-center gap-1">
                                <Lock className="size-3" aria-hidden />
                                {t(`reasons.${c.reason ?? "unavailable"}`)}
                              </span>
                            ) : (
                              t(`modes.${existing?.mode ?? (choosing ? mode : c.mode)}`)
                            )}
                          </span>
                        </span>
                      </label>
                      {choosing ? (
                        <fieldset className="flex flex-col gap-2 border-t border-line px-4 py-3">
                          <legend className="sr-only">{t("how", { channel: c.label })}</legend>
                          <div className="inline-flex w-fit gap-1 rounded-lg bg-fg/5 p-1">
                            {([own, "feed"] as const).map((option) => (
                              <label
                                key={option}
                                className="inline-flex cursor-pointer items-center gap-1.5 rounded-md px-2.5 py-1 text-xs font-semibold text-muted transition-colors has-[:checked]:bg-surface has-[:checked]:text-fg has-[:checked]:shadow-sm has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-focus"
                              >
                                <input
                                  type="radio"
                                  className="sr-only"
                                  name={`mode-${c.channel}`}
                                  value={option}
                                  checked={mode === option}
                                  onChange={() => setModes((m) => ({ ...m, [c.channel]: option }))}
                                />
                                {option === "feed" ? <Rss className="size-3.5" aria-hidden /> : option === "companion" ? <Bot className="size-3.5" aria-hidden /> : <ClipboardList className="size-3.5" aria-hidden />}
                                {t(option === "feed" ? "howFeed" : option === "companion" ? "howAuto" : "howKit")}
                              </label>
                            ))}
                          </div>
                          <p className="text-xs text-muted">{t(mode === "feed" ? "feedNote" : mode === "companion" ? "autoNote" : "kitNote", { channel: c.label })}</p>
                        </fieldset>
                      ) : checked && isBoard(c) ? (
                        <p className="border-t border-line px-4 py-3 text-xs text-muted">{t(served ? "autoNote" : "kitNote", { channel: c.label })}</p>
                      ) : null}
                    </li>
                  );
                })}
              </ul>
            </section>
          );
        })}
      </div>

      <aside className="flex flex-col gap-4 xl:sticky xl:top-20 xl:self-start">
        <Card>
          <CardHeader title={t("summary")} icon={<Rocket className="size-5" strokeWidth={1.75} aria-hidden />} />
          <CardBody className="flex flex-col gap-4">
            <p className="text-sm text-muted">{chosen.length ? t("selected", { count: chosen.length }) : t("pick")}</p>
            <Field label={t("schedule")} hint={t("scheduleHint")}>
              {(p) => <ScheduleField id={p.id} label={t("schedule")} value={schedule} onChange={setSchedule} />}
            </Field>
            <Button
              variant="primary"
              size="lg"
              loading={busy}
              disabled={!chosen.length || unresolvedFlags > 0 || closed}
              onClick={publish}
              icon={schedule ? <CalendarClock className="size-4" aria-hidden /> : <Rocket className="size-4" aria-hidden />}
            >
              {approvalRequired ? t("submitForApproval") : schedule ? t("schedulePublish") : t("publishNow")}
            </Button>
            {approvalRequired ? <p className="text-xs text-muted">{t("approvalNote")}</p> : null}
          </CardBody>
        </Card>
        <Card>
          <CardHeader title={t("live")} />
          {(pubs.data?.items ?? []).length === 0 ? (
            <p className="px-5 py-6 text-center text-sm text-muted">{t("noneYet")}</p>
          ) : (
            <ul className="divide-y divide-line">
              {(pubs.data?.items ?? []).map((p) => (
                <li key={p.id} className="flex flex-col gap-2 px-5 py-3">
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex min-w-0 items-center gap-2 text-sm font-semibold">
                      <ChannelIcon channel={p.channel} className="size-4 shrink-0" />
                      <span className="truncate">{p.label}</span>
                      {p.mode === "feed" ? <Badge tone="neutral">{t("howFeed")}</Badge> : null}
                      {p.mode === "companion" ? <Badge tone="violet">{t("howAuto")}</Badge> : null}
                    </span>
                    <PublicationBadge status={p.status} />
                  </div>
                  {p.mode === "companion" ? tasksFor(p).map((task) => <TaskLine key={task.id} task={task} label={p.label} />) : null}
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
                    <span>{t("clicks", { count: formatNumber(p.stats.clicks, locale) })}</span>
                    <span>{t("applies", { count: formatNumber(p.stats.applies, locale) })}</span>
                    {p.mode === "feed" && p.status === "published" ? (
                      <span>{feedRead(p.channel) ? t("feedRead", { when: relativeTime(feedRead(p.channel) as string, locale) }) : t("feedNeverRead")}</span>
                    ) : null}
                    {p.mode === "companion" && p.status === "published" ? (
                      <span>{p.synced_at ? t("companion.synced", { when: relativeTime(p.synced_at, locale) }) : t("companion.neverSynced")}</span>
                    ) : null}
                    {p.scheduled_at && p.status === "scheduled" ? <span>{formatDateTime(p.scheduled_at, locale)}</span> : null}
                    {p.last_error ? <span className="text-danger-700 dark:text-red-copper">{p.last_error}</span> : null}
                  </div>
                  <div className="flex flex-wrap items-center gap-1">
                    {p.url ? (
                      <a
                        href={p.mode === "feed" ? `${p.url}?preview=true` : p.url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-sky-700 hover:bg-sky/10 dark:text-sky"
                      >
                        <ExternalLink className="size-3.5" aria-hidden />
                        {t(p.mode === "feed" ? "viewFeed" : "view")}
                      </a>
                    ) : null}
                    {p.mode === "companion" && p.links?.manage_url ? (
                      <a
                        href={p.links.manage_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-sky-700 hover:bg-sky/10 dark:text-sky"
                      >
                        <Settings2 className="size-3.5" aria-hidden />
                        {t("companion.manageAd")}
                      </a>
                    ) : null}
                    {p.mode === "companion" && p.links?.applicants_url ? (
                      <a
                        href={p.links.applicants_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs font-medium text-sky-700 hover:bg-sky/10 dark:text-sky"
                      >
                        <Users className="size-3.5" aria-hidden />
                        {t("companion.boardApplicants")}
                      </a>
                    ) : null}
                    {p.mode === "feed" && p.url ? <CopyButton value={p.url} label={t("feedAddress")} /> : null}
                    {p.mode !== "careers" && p.mode !== "companion" ? <CopyButton value={p.tracking_url} label={t("tracking")} /> : null}
                    {served && p.mode === "companion" && p.status === "published" && p.links?.applicants_url ? (
                      <Button
                        size="sm"
                        variant="soft"
                        disabled={tasksFor(p).some((task) => task.kind === "sync_applicants")}
                        onClick={() => action(p, "sync")}
                        icon={<ScanSearch className="size-3.5" aria-hidden />}
                      >
                        {t("companion.syncNow")}
                      </Button>
                    ) : null}
                    {p.status === "awaiting_manual" ? (
                      <>
                        {served ? (
                          <Button size="sm" variant="soft" onClick={() => action(p, "automatic")} icon={<Bot className="size-3.5" aria-hidden />}>
                            {t("companion.switch")}
                          </Button>
                        ) : null}
                        <Button size="sm" variant="ghost" onClick={() => setKit(p)} icon={<ClipboardList className="size-3.5" aria-hidden />}>
                          {t("openKit")}
                        </Button>
                      </>
                    ) : null}
                    {p.status === "failed" ? (
                      <Button size="sm" variant="ghost" onClick={() => action(p, "retry")} icon={<RefreshCw className="size-3.5" aria-hidden />}>
                        {common("retry")}
                      </Button>
                    ) : null}
                    {p.status !== "removed" ? (
                      <Button size="sm" variant="ghost" onClick={() => action(p, "remove")} icon={<Trash2 className="size-3.5" aria-hidden />}>
                        {t("remove")}
                      </Button>
                    ) : null}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </aside>

      <Dialog
        open={kit !== null}
        onClose={() => setKit(null)}
        title={t("kitTitle", { channel: kit?.label ?? "" })}
        description={t("kitBody")}
        size="lg"
        footer={
          <>
            <Button variant="ghost" onClick={() => setKit(null)}><X aria-hidden />
              {common("close")}
            </Button>
            <Button variant="primary" disabled={postedUrl.length < 8} onClick={() => kit && action(kit, "posted")} icon={<Check className="size-4" aria-hidden />}>
              {t("markPosted")}
            </Button>
          </>
        }
      >
        {kit ? (
          <div className="flex flex-col gap-4">
            <div>
              <div className="mb-1 flex items-center justify-between">
                <span className="text-sm font-bold">{t("kitText")}</span>
                <CopyButton value={kit.manual_kit?.text ?? kit.variant_text ?? ""} />
              </div>
              <pre
                tabIndex={0}
                aria-label={t("kitText")}
                className="max-h-64 overflow-y-auto whitespace-pre-wrap rounded-xl bg-surface-2 p-4 font-sans text-sm leading-7 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
              >
                {kit.manual_kit?.text ?? kit.variant_text}
              </pre>
            </div>
            <ol className="flex flex-col gap-2">
              {(kit.manual_kit?.checklist ?? []).map((step, index) => (
                <li key={step} className="flex items-start gap-3 text-sm">
                  <Badge tone="violet" className="shrink-0 tabular-nums">
                    {formatNumber(index + 1, locale)}
                  </Badge>
                  {step}
                </li>
              ))}
            </ol>
            <Field label={t("postedUrl")} hint={t("postedHint")}>
              {(p) => <Input {...p} dir="ltr" value={postedUrl} onChange={(e) => setPostedUrl(e.target.value)} placeholder="https://" />}
            </Field>
          </div>
        ) : null}
      </Dialog>
    </div>
  );
}
