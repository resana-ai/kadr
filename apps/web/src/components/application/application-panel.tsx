"use client";

import { Badge } from "@resana/ui/badge";
import { Button, buttonClass } from "@resana/ui/button";
import { cn } from "@resana/ui/cn";
import { Dialog } from "@resana/ui/dialog";
import { Avatar, EmptyState, Skeleton } from "@resana/ui/feedback";
import { Select, Textarea } from "@resana/ui/input";
import { formatDate, formatDateTime, relativeTime } from "@resana/ui/jalali";
import { Menu } from "@resana/ui/menu";
import { Tabs } from "@resana/ui/tabs";
import { useToast } from "@resana/ui/toast";
import {
  ArrowLeftRight,
  BadgeCheck,
  Bell,
  BellOff,
  CalendarPlus,
  Eye,
  FileSignature,
  FileText,
  Lock,
  Mail,
  MessageSquare,
  MoreHorizontal,
  Phone,
  Quote,
  RefreshCw,
  RotateCcw,
  ThumbsDown,
  ThumbsUp,
  UserCheck,
  X,
  XCircle,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useRef, useState } from "react";
import { ResumeReview } from "@/components/candidates/resume-review";
import { ApplicationStatusBadge, BandBadge } from "@/components/chips";
import { ApplicationFields } from "@/components/fields/application-fields";
import { useMe } from "@/components/me-context";
import { NextSteps } from "@/components/next-steps";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import { needsReview } from "@/lib/contact-review";
import { stageName } from "@/lib/format";
import type { Job, ScreeningCriterion } from "@/lib/types";
import { ApplicationTimeline } from "./application-timeline";
import { HireDialog } from "./hire-dialog";
import { MessagesTab } from "./messages-tab";
import { NoteItem } from "./note-item";
import { OfferDialog } from "./offer-dialog";
import { RejectDialog } from "./reject-dialog";
import { ReopenDialog } from "./reopen-dialog";
import { ScheduleDialog } from "./schedule-dialog";
import { SharedInvitation } from "./shared-invitation";
import { TagEditor } from "./tag-editor";
import { TransferDialog } from "./transfer-dialog";
import { useApplication, useRefreshApplication } from "./use-application";

const VERDICT_TONE = { met: "success", partial: "sky", not_met: "danger", unknown: "neutral" } as const;
const VOTES = ["strong_no", "no", "yes", "strong_yes"] as const;

export function ApplicationPanel({
  applicationId,
  stages,
  team,
  onChanged,
}: {
  applicationId: string;
  stages: { id: string; name: string; name_en?: string | null; category: string }[];
  team: Job["team"];
  onChanged?: () => void;
}) {
  const t = useTranslations("application");
  const common = useTranslations("common");
  const check = useTranslations("candidates.review");
  const cats = useTranslations("stageCategory");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const me = useMe();
  const { app, screening, notes, votes } = useApplication(applicationId);
  const refresh = useRefreshApplication();
  const [tab, setTab] = useState("summary");
  const reviewResume = useRef(false);
  const [timelineRefresh, setTimelineRefresh] = useState(0);
  const [dialog, setDialog] = useState<"reject" | "hire" | "schedule" | "offer" | "transfer" | "reopen" | null>(null);
  const [note, setNote] = useState("");
  const [privateNote, setPrivateNote] = useState(false);
  const [busy, setBusy] = useState(false);
  const [revealing, setRevealing] = useState(false);
  const [revealReason, setRevealReason] = useState("");

  const data = app.data;
  if (app.isLoading || !data) {
    return (
      <div className="flex flex-col gap-4">
        <Skeleton className="h-16" />
        <Skeleton className="h-40" />
        <Skeleton className="h-64" />
      </div>
    );
  }
  const caps = data.capabilities;
  const jobId = data.job_id;
  const done = async () => {
    await refresh(applicationId, jobId);
    onChanged?.();
  };

  async function move(stageId: string) {
    try {
      await api(`/v1/applications/${applicationId}/move`, { body: { to_stage_id: stageId } });
      await done();
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    }
  }

  async function addNote() {
    if (!note.trim()) return;
    setBusy(true);
    try {
      const mentions = team.filter((m) => note.includes(`@${m.name.split(" ")[0]}`)).map((m) => m.user_id);
      await api(`/v1/applications/${applicationId}/notes`, { body: { body: note, mentions, visibility: privateNote ? "private" : "team" } });
      setNote("");
      await refresh(applicationId);
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  async function vote(value: string) {
    try {
      await api(`/v1/applications/${applicationId}/votes`, { body: { vote: value } });
      await refresh(applicationId, jobId);
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    }
  }

  async function reveal() {
    if (revealReason.trim().length < 10) return;
    try {
      await api(`/v1/applications/${applicationId}/reveal-identity`, { body: { reason: revealReason } });
      setRevealing(false);
      setRevealReason("");
      await refresh(applicationId);
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    }
  }

  async function openResume() {
    try {
      const res = await api<{ url: string }>(`/v1/applications/${applicationId}/resume`);
      window.open(res.url, "_blank", "noopener,noreferrer");
    } catch {
      toast.push({ tone: "error", title: common("errorTitle"), description: t("originalUnavailable") });
    }
  }

  async function toggleFollow() {
    if (!data) return;
    try {
      await api(`/v1/applications/${applicationId}/follow`, { method: data.following ? "DELETE" : "POST", body: data.following ? undefined : {} });
      await refresh(applicationId);
      toast.push({ tone: "success", title: data.following ? t("unfollowed") : t("followed") });
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    }
  }

  async function rerunScreening() {
    try {
      await api(`/v1/applications/${applicationId}/screening/rerun`, { body: {} });
      await done();
      toast.push({ tone: "success", title: t("rerunQueued") });
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    }
  }

  async function reviewScreening(decision: "accept") {
    try {
      await api(`/v1/applications/${applicationId}/screening/review`, { body: { decision } });
      await done();
      toast.push({ tone: "success", title: t("reviewed") });
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    }
  }

  const c = data.candidate;
  const holdEmail = c.emails.length > 0 && needsReview(c.field_sources, "email");
  const holdPhone = c.phones.length > 0 && needsReview(c.field_sources, "phone");
  const canReview = me.user.actor_type === "user" && ["owner", "admin", "recruiter"].includes(me.role);
  const active = data.status === "active";
  const movable = stages.filter((s) => !["hired", "rejected"].includes(s.category));
  const closed = data.status === "rejected" || data.status === "withdrawn";
  const more = [
    ...(caps.manage && active
      ? [{ id: "transfer", label: t("transfer"), icon: <ArrowLeftRight className="size-4" aria-hidden />, onSelect: () => setDialog("transfer") }]
      : []),
    ...(caps.manage && active && data.resume.file_id
      ? [{ id: "rerun", label: t("rerun"), icon: <RefreshCw className="size-4" aria-hidden />, onSelect: () => void rerunScreening() }]
      : []),
    {
      id: "follow",
      label: data.following ? t("unfollow") : t("follow"),
      icon: data.following ? <BellOff className="size-4" aria-hidden /> : <Bell className="size-4" aria-hidden />,
      onSelect: () => void toggleFollow(),
    },
  ];

  return (
    <div className="flex flex-col gap-5">
      <section className="flex flex-col gap-4">
        <div className="flex items-start gap-3">
          {c.anonymized ? (
            <span className="grid size-12 shrink-0 place-items-center rounded-full bg-accent/12 text-accent">
              <Lock className="size-5" strokeWidth={1.75} aria-hidden />
            </span>
          ) : (
            <Avatar name={c.display_name} size={48} />
          )}
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-2">
              <h3 className="text-xl font-bold">{c.display_name}</h3>
              {data.following ? <Bell className="size-4 text-accent" strokeWidth={2} aria-label={t("following")} /> : null}
              <BandBadge band={data.band} status={active ? data.screening_status : undefined} />
              <ApplicationStatusBadge status={data.status} />
            </div>
            <p className="mt-0.5 text-sm text-muted">{[c.headline, c.city].filter(Boolean).join(" · ") || data.job_title}</p>
            <p className="mt-1 text-xs text-muted">
              {t("applied", { when: relativeTime(data.applied_at, locale) })} · {t(`sources.${data.source.type}`)}
              {data.source.channel ? ` (${data.source.channel})` : ""}
            </p>
          </div>
        </div>
        <ResumeReview
          sources={c.field_sources}
          anonymous={c.anonymized || data.resume.anonymized || data.status === "withdrawn"}
          emailVisible={!c.contact_hidden && c.emails.length > 0}
          phoneVisible={!c.contact_hidden && c.phones.length > 0}
          onReview={tab !== "resume" && data.resume.file_id && data.resume.parse_status !== "rejected"
            ? () => {
                reviewResume.current = true;
                setTab("resume");
              }
            : undefined}
        />
        {!c.anonymized && !c.contact_hidden && (c.emails.length || c.phones.length) ? (
          <div className="flex flex-wrap gap-2 text-sm">
            {holdEmail || holdPhone ? (
              canReview && !data.resume.anonymized && data.status !== "withdrawn" ? (
                <Link href={`/candidates/${encodeURIComponent(c.id)}#contact-review`} className={buttonClass({ size: "sm", variant: "outline" })}>
                  {check("openContact")}
                </Link>
              ) : <p className="text-muted">{check("ask")}</p>
            ) : null}
            {!holdEmail && c.emails.map((e) => (
              <a key={e} href={`mailto:${e}`} className="inline-flex min-h-11 min-w-0 max-w-full items-center gap-1.5 rounded-full bg-fg/5 px-3 py-1 font-latin [overflow-wrap:anywhere] hover:bg-fg/10" dir="ltr">
                <Mail className="size-3.5" strokeWidth={1.75} aria-hidden />
                {e}
              </a>
            ))}
            {!holdPhone && c.phones.map((p) => (
              <a key={p} href={`tel:${p}`} className="inline-flex min-h-11 min-w-0 max-w-full items-center gap-1.5 rounded-full bg-fg/5 px-3 py-1 font-latin [overflow-wrap:anywhere] hover:bg-fg/10" dir="ltr">
                <Phone className="size-3.5" strokeWidth={1.75} aria-hidden />
                {p}
              </a>
            ))}
          </div>
        ) : null}
        {c.anonymized ? (
          <div className="flex items-center justify-between gap-3 rounded-xl border border-accent/25 bg-accent/5 px-4 py-3 text-sm">
            <span>{t("anonymous")}</span>
            {caps.reveal ? (
              <Button size="sm" variant="ghost" onClick={() => setRevealing(true)} icon={<Eye className="size-4" strokeWidth={1.75} aria-hidden />}>
                {t("reveal")}
              </Button>
            ) : null}
          </div>
        ) : null}
        {active ? <NextSteps applicationId={applicationId} /> : null}
        <div className="flex flex-wrap items-center gap-2">
          {caps.move && active ? (
            <>
              <label className="sr-only" htmlFor={`stage-${applicationId}`}>
                {t("stage")}
              </label>
              <Select id={`stage-${applicationId}`} value={data.stage.id} onChange={(e) => move(e.target.value)} className="h-9 w-auto min-w-40">
                {movable.map((s) => (
                  <option key={s.id} value={s.id}>
                    {stageName(s, locale)} · {cats(s.category)}
                  </option>
                ))}
              </Select>
            </>
          ) : (
            <Badge tone="neutral">{stageName(data.stage, locale)}</Badge>
          )}
          {caps.move && active ? (
            <Button size="sm" variant="outline" onClick={() => setDialog("schedule")} icon={<CalendarPlus className="size-4" strokeWidth={1.75} aria-hidden />}>
              {t("schedule")}
            </Button>
          ) : null}
          {caps.offer && active && data.stage.category === "offer" && !data.offer ? (
            <Button size="sm" variant="outline" onClick={() => setDialog("offer")} icon={<FileSignature className="size-4" strokeWidth={1.75} aria-hidden />}>
              {t("offer")}
            </Button>
          ) : null}
          {data.status === "hired" && data.start_date ? (
            <Badge tone="neutral">
              {locale === "fa" ? "شروع به کار" : "First day"} · <time dateTime={data.start_date}>{formatDate(data.start_date, locale)}</time>
            </Badge>
          ) : null}
          {data.offer ? (
            <Link href={`/offers/${data.offer.id}`} className={buttonClass({ size: "sm", variant: "soft" })}>
              <FileSignature className="size-4" strokeWidth={1.75} aria-hidden />
              {t("viewOffer")}
            </Link>
          ) : null}
          {caps.hire && active ? (
            <Button size="sm" variant="ghost" onClick={() => setDialog("hire")} icon={<UserCheck className="size-4" strokeWidth={1.75} aria-hidden />}>
              {t("hire")}
            </Button>
          ) : null}
          {(caps.reject || caps.move) && active ? (
            <Button size="sm" variant="ghost" className="text-danger-700 hover:bg-red-copper/10 dark:text-red-copper" onClick={() => setDialog("reject")} icon={<XCircle className="size-4" strokeWidth={1.75} aria-hidden />}>
              {caps.reject ? t("reject") : t("proposeReject")}
            </Button>
          ) : null}
          {closed && caps.reject ? (
            <Button size="sm" variant="outline" onClick={() => setDialog("reopen")} icon={<RotateCcw className="size-4" strokeWidth={1.75} aria-hidden />}>
              {t("reopen")}
            </Button>
          ) : null}
          {data.status === "rejection_scheduled" ? (
            <Button
              size="sm"
              variant="outline"
              onClick={async () => {
                await api(`/v1/applications/${applicationId}/reject/cancel`, { body: {} });
                await done();
              }}
            ><X aria-hidden />
              {t("cancelReject")}
            </Button>
          ) : null}
          <span className="ms-auto">
            <Menu
              label={t("more")}
              trigger={(props) => (
                <Button {...props} size="sm" variant="ghost" aria-label={t("more")} icon={<MoreHorizontal className="size-4" aria-hidden />}>
                  <span className="sr-only">{t("more")}</span>
                </Button>
              )}
              items={more}
            />
          </span>
        </div>
        <TagEditor applicationId={applicationId} tags={data.tags} version={data.version} editable={Boolean(caps.move)} onChanged={() => done()} />
        <SharedInvitation
          key={applicationId}
          application={data}
          applicationId={applicationId}
          onVerify={async () => {
            const fresh = await app.refetch();
            return fresh.isSuccess ? fresh.data : undefined;
          }}
          onTimeline={() => {
            setTab("timeline");
            setTimelineRefresh((version) => version + 1);
          }}
        />
        {data.rejection_send_at && data.status === "rejection_scheduled" ? (
          <p className="text-xs text-muted">{t("rejectionAt", { when: formatDateTime(data.rejection_send_at, locale) })}</p>
        ) : null}
      </section>

      <Tabs
        label={t("tabs.label")}
        value={tab}
        onChange={setTab}
        items={[
          { id: "summary", label: t("tabs.summary") },
          { id: "resume", label: t("tabs.resume") },
          { id: "notes", label: t("tabs.notes"), count: notes.data?.items.length },
          ...(caps.message ? [{ id: "messages", label: t("tabs.messages") }] : []),
          { id: "timeline", label: t("tabs.timeline") },
        ]}
      />

      {tab === "summary" ? (
        <div className="flex flex-col gap-4">
          {screening.data && screening.data.criteria.length > 0 ? (
            <section aria-labelledby="screening-title" className="flex flex-col gap-3">
              <div className="flex items-center justify-between gap-2">
                <h4 id="screening-title" className="font-bold">
                  {t("screening")}
                </h4>
                {active && data.needs_review && caps.move ? (
                  <Button size="sm" variant="soft" onClick={() => reviewScreening("accept")} icon={<BadgeCheck className="size-4" aria-hidden />}>
                    {t("acceptScreening")}
                  </Button>
                ) : null}
              </div>
              <p className="text-xs text-muted">{t("screeningNote")}</p>
              <ul className="flex flex-col gap-2">
                {screening.data.criteria.map((item: ScreeningCriterion) => (
                  <li key={item.criterion_id} className="rounded-xl border border-line p-3">
                    <div className="flex items-start justify-between gap-3">
                      <p className="text-sm font-medium">
                        {item.text}
                        {item.kind === "must" ? <span className="ms-2 text-xs text-accent">{t("must")}</span> : null}
                      </p>
                      <Badge tone={VERDICT_TONE[item.verdict]} className="shrink-0">
                        {t(`verdicts.${item.verdict}`)}
                      </Badge>
                    </div>
                    {item.evidence.map((ev) => (
                      <blockquote key={ev.quote} className="mt-2 flex gap-2 rounded-xl bg-surface-2 p-2.5 text-xs leading-6 text-muted">
                        <Quote className="size-3.5 shrink-0 text-accent" strokeWidth={1.75} aria-hidden />
                        <span>
                          {ev.quote}
                          {ev.page ? <span className="ms-1 text-[0.6875rem]">({t("page", { page: ev.page })})</span> : null}
                        </span>
                      </blockquote>
                    ))}
                  </li>
                ))}
              </ul>
              {screening.data.prompt_version ? (
                <p className="text-[0.6875rem] text-muted">{t("model", { model: screening.data.model_version ?? "", prompt: screening.data.prompt_version })}</p>
              ) : null}
            </section>
          ) : active ? (
            <p className="rounded-xl bg-surface-2 p-4 text-sm text-muted">{t.has(`screeningStatus.${data.screening_status}`) ? t(`screeningStatus.${data.screening_status}`) : data.screening_status}</p>
          ) : null}
          {data.knockout_flags.length ? (
            <section className="rounded-xl border border-copper/40 bg-copper/5 p-3">
              <h4 className="text-sm font-bold text-copper-700 dark:text-copper">{t("knockouts")}</h4>
              <ul className="mt-1 list-inside list-disc text-sm">
                {data.knockout_flags.map((k, i) => (
                  <li key={i}>{String(k.question ?? k.label ?? "")}</li>
                ))}
              </ul>
            </section>
          ) : null}
          <ApplicationFields applicationId={applicationId} />
          {data.answers.length ? (
            <section>
              <h4 className="mb-2 font-bold">{t("answers")}</h4>
              <dl className="flex flex-col gap-2">
                {data.answers.map((a) => (
                  <div key={a.question_id} className="rounded-xl bg-surface-2 p-3 text-sm">
                    <dt className="text-muted">{a.label}</dt>
                    <dd className="mt-0.5 font-medium">{typeof a.value === "boolean" ? (a.value ? common("yes") : common("no")) : String(a.value ?? "—")}</dd>
                  </div>
                ))}
              </dl>
            </section>
          ) : null}
          {data.cover_letter ? (
            <section>
              <h4 className="mb-2 font-bold">{t("cover")}</h4>
              <p dir="auto" className="whitespace-pre-wrap rounded-xl bg-surface-2 p-3 text-start text-sm leading-7 [overflow-wrap:anywhere]">{data.cover_letter}</p>
            </section>
          ) : null}
        </div>
      ) : null}

      {tab === "resume" ? (
        <div
          tabIndex={-1}
          ref={(node) => {
            if (node && reviewResume.current) {
              reviewResume.current = false;
              node.focus();
            }
          }}
          className="flex flex-col gap-3"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <p className="text-sm text-muted">{data.resume.anonymized ? t("resumeAnonymous") : t("resumeParsed")}</p>
            {!c.anonymized && !data.resume.anonymized && data.resume.file_id && data.status !== "withdrawn" && data.resume.parse_status !== "rejected" ? (
              <Button className="min-h-11 shrink-0" variant="outline" onClick={openResume} icon={<FileText className="size-4" strokeWidth={1.75} aria-hidden />}>
                {t("original")}
              </Button>
            ) : null}
          </div>
          {data.resume.pages.length && data.resume.parse_status !== "rejected" ? (
            data.resume.pages.map((page, i) => (
              <article key={i} dir="auto" className="whitespace-pre-wrap rounded-xl border border-line bg-surface-2 p-4 text-start text-sm leading-7 [overflow-wrap:anywhere]">
                {page}
              </article>
            ))
          ) : (
            <EmptyState art="document" title={t("noResume")} description={t.has(`parse.${data.resume.parse_status}`) ? t(`parse.${data.resume.parse_status}`) : undefined} className="py-8" />
          )}
        </div>
      ) : null}

      {tab === "notes" ? (
        <div className="flex flex-col gap-4">
          <section className="rounded-xl border border-line p-3">
            <p className="mb-2 text-sm font-bold">{t("votes")}</p>
            <div role="group" aria-label={t("votes")} className="grid grid-cols-4 gap-1.5">
              {VOTES.map((v) => (
                <button
                  key={v}
                  type="button"
                  aria-pressed={votes.data?.mine === v}
                  onClick={() => vote(v)}
                  className={cn(
                    "flex h-10 items-center justify-center gap-1 rounded-xl border text-xs font-semibold transition-colors",
                    votes.data?.mine === v ? (v.includes("no") ? "border-red-copper bg-red-copper/10 text-danger-700 dark:text-red-copper" : "border-success bg-success/10 text-success-700 dark:text-success") : "border-line hover:bg-fg/5",
                  )}
                >
                  {v.includes("no") ? <ThumbsDown className="size-3.5" aria-hidden /> : <ThumbsUp className="size-3.5" aria-hidden />}
                  {t(`voteLabels.${v}`)}
                </button>
              ))}
            </div>
            <p className="mt-2 text-xs text-muted">
              {votes.data?.hidden ? t("votesHidden", { count: votes.data.count }) : t("votesVisible")}
            </p>
            {!votes.data?.hidden && votes.data?.votes.length ? (
              <ul className="mt-2 flex flex-wrap gap-1.5">
                {votes.data.votes.map((v) => (
                  <li key={v.user_id}>
                    <Badge tone={v.vote.includes("no") ? "danger" : "success"}>
                      {v.name}: {t(`voteLabels.${v.vote}`)}
                    </Badge>
                  </li>
                ))}
              </ul>
            ) : null}
          </section>
          <section className="flex flex-col gap-2">
            <label htmlFor={`note-${applicationId}`} className="text-sm font-bold">
              {t("addNote")}
            </label>
            <Textarea
              id={`note-${applicationId}`}
              value={note}
              onChange={(e) => setNote(e.target.value)}
              rows={3}
              placeholder={t("notePlaceholder")}
              onKeyDown={(e) => {
                if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) void addNote();
              }}
            />
            <div className="flex items-center justify-between gap-2">
              <label className="flex items-center gap-2 text-xs text-muted">
                <input type="checkbox" checked={privateNote} onChange={(e) => setPrivateNote(e.target.checked)} className="accent-sky-700" />
                {t("private")}
              </label>
              <Button size="sm" variant="solid" onClick={addNote} loading={busy} disabled={!note.trim()} icon={<MessageSquare className="size-4" aria-hidden />}>
                {t("post")}
              </Button>
            </div>
          </section>
          <ul className="flex flex-col gap-3">
            {(notes.data?.items ?? []).map((n) => (
              <NoteItem key={n.id} note={n} mine={n.author.type === "user" && n.author.id === me.user.id} onChanged={() => refresh(applicationId)} />
            ))}
          </ul>
        </div>
      ) : null}

      {tab === "messages" ? <MessagesTab applicationId={applicationId} /> : null}

      {tab === "timeline" ? (
        <ApplicationTimeline applicationId={applicationId} refresh={timelineRefresh} />
      ) : null}

      <Dialog
        open={revealing}
        onClose={() => setRevealing(false)}
        title={t("reveal")}
        description={t("revealBody")}
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setRevealing(false)}><X aria-hidden />
              {common("cancel")}
            </Button>
            <Button variant="solid" onClick={reveal} disabled={revealReason.trim().length < 10}><Eye aria-hidden />
              {t("revealConfirm")}
            </Button>
          </>
        }
      >
        <label htmlFor={`reveal-${applicationId}`} className="mb-1.5 block text-sm font-medium">
          {t("revealReason")}
        </label>
        <Textarea id={`reveal-${applicationId}`} value={revealReason} onChange={(e) => setRevealReason(e.target.value)} rows={3} />
      </Dialog>
      <RejectDialog applicationId={applicationId} displayName={c.display_name} open={dialog === "reject"} onClose={() => setDialog(null)} onDone={() => void done()} />
      <HireDialog applicationId={applicationId} displayName={c.display_name} open={dialog === "hire"} onClose={() => setDialog(null)} onDone={() => void done()} />
      <ScheduleDialog applicationId={applicationId} displayName={c.display_name} team={team} open={dialog === "schedule"} onClose={() => setDialog(null)} onDone={() => void done()} />
      <OfferDialog applicationId={applicationId} displayName={c.display_name} open={dialog === "offer"} onClose={() => setDialog(null)} />
      <TransferDialog
        applicationId={applicationId}
        currentJobId={jobId}
        displayName={c.display_name}
        open={dialog === "transfer"}
        onClose={() => setDialog(null)}
        onDone={(target) => void refresh(applicationId, target).then(() => onChanged?.())}
      />
      <ReopenDialog
        applicationId={applicationId}
        displayName={c.display_name}
        stages={stages}
        notified={Boolean(data.rejection_notified)}
        open={dialog === "reopen"}
        onClose={() => setDialog(null)}
        onDone={() => void done()}
      />
    </div>
  );
}
