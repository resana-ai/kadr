import { PanelHeader } from "@/components/hiring-scene";
import { Badge } from "@resana/ui/badge";
import { Card, CardHeader } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { EmptyState } from "@resana/ui/feedback";
import { formatDateTime, formatNumber, relativeTime } from "@resana/ui/jalali";
import { Bot, BriefcaseBusiness, Coins, ExternalLink, FileSignature, Inbox, Quote, Scale, TriangleAlert, UserRound } from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations } from "next-intl/server";
import { DecisionButtons, DraftButtons } from "@/components/approvals/approval-actions";
import { RequestValues } from "@/components/approvals/request-values";
import { ReassignButton } from "@/components/approvals/reassign-button";
import { ReviewRequestActions } from "@/components/approvals/review-request-actions";
import { PageHeader } from "@/components/page-header";
import { Link } from "@/i18n/navigation";
import { apiGet, apiTry } from "@/lib/api/server";
import type { ActionDraft, ApprovalRequest, Me, Member, StuckApproval } from "@/lib/types";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "approvals" });
  return { title: t("title") };
}

interface ReviewRequest {
  id: string;
  application_id: string;
  job_id: string;
  display_name: string;
  job_title: string;
  job_title_en: string | null;
  status: "open" | "assigned" | "resolved";
  reason: string | null;
  reviewer_id: string | null;
  previous_decider_id: string | null;
  due_at: string;
  overdue: boolean;
  outcome: string | null;
  created_at: string;
}

interface Reason {
  code: string;
  label_fa: string;
  label_en: string;
}

function channelName(value: { channel: string } | string): string {
  return typeof value === "string" ? value : value.channel;
}

const TILE_TONE = {
  violet: "bg-accent/10 text-accent",
  copper: "bg-copper/12 text-copper-700 dark:text-copper",
  sky: "bg-sky/12 text-sky-700 dark:text-sky",
} as const;

export default async function ApprovalsPage() {
  const locale = (await getLocale()) as "fa" | "en";
  const t = await getTranslations("approvals");
  const rr = await getTranslations("reviewRequests");
  const [data, me, requests, reasons, members] = await Promise.all([
    apiGet<{ approvals: ApprovalRequest[]; drafts: ActionDraft[]; stuck: StuckApproval[] }>("/v1/approvals"),
    apiGet<Me>("/v1/me"),
    apiTry<{ items: ReviewRequest[] }>("/v1/review-requests"),
    apiTry<{ items: Reason[] }>("/v1/rejection-reasons"),
    apiTry<{ items: Member[] }>("/v1/members"),
  ]);
  const title = (main: string | null, en: string | null) => (locale === "en" ? en || main : main) ?? "";
  const reasonLabel = new Map((reasons?.items ?? []).map((r) => [r.code, locale === "en" ? r.label_en : r.label_fa]));
  const memberName = new Map((members?.items ?? []).map((m) => [m.user_id, m.name]));
  const openRequests = (requests?.items ?? []).filter((r) => r.status !== "resolved");
  const canManage = (me.capabilities["job.manage"] ?? "none") !== "none";
  const tiles = [
    { id: "decisions", label: t("requests"), value: data.approvals.length, icon: Inbox, tone: "violet" },
    { id: "drafts", label: t("drafts"), value: data.drafts.length, icon: Bot, tone: "copper" },
    { id: "reviews", label: rr("title"), value: openRequests.length, icon: Scale, tone: "sky" },
  ] as const;

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-6">
      <PanelHeader compact initial={2} review="pipeline_insights">
        <PageHeader tile={false} title={t("title")} description={t("description")} />
      </PanelHeader>
      <nav aria-label={t("sections")} className="grid gap-3 sm:grid-cols-3">
        {tiles.map((tile) => (
          <a
            key={tile.id}
            href={`#${tile.id}`}
            className="surface-card group flex items-center gap-4 px-5 py-4 transition-shadow hover:shadow-[0_10px_30px_-18px_rgb(31_26_61/0.45)] focus-visible:outline-2 focus-visible:outline-accent"
          >
            <span className={cn("grid size-11 place-items-center rounded-xl", TILE_TONE[tile.tone])} aria-hidden>
              <tile.icon className="size-5" strokeWidth={1.75} />
            </span>
            <span className="min-w-0">
              <span className="block text-2xl font-bold tabular-nums">{formatNumber(tile.value, locale)}</span>
              <span className="block truncate text-sm text-muted group-hover:text-fg">{tile.label}</span>
            </span>
          </a>
        ))}
      </nav>

      <Card id="decisions" className="scroll-mt-24">
        <CardHeader title={t("requests")} description={t("requestsHint")} icon={<Inbox className="size-4" strokeWidth={1.75} />} action={data.approvals.length ? <Badge tone="violet">{formatNumber(data.approvals.length, locale)}</Badge> : null} />
        {data.approvals.length === 0 ? (
          <EmptyState art="inbox" title={t("empty")} className="py-10" />
        ) : (
          <ul className="divide-y divide-line">
            {data.approvals.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
                <span className="grid size-10 place-items-center rounded-xl bg-accent/10 text-accent" aria-hidden>
                  {a.type === "job" ? <BriefcaseBusiness className="size-5" strokeWidth={1.75} /> : <FileSignature className="size-5" strokeWidth={1.75} />}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="flex flex-wrap items-center gap-2">
                    <Badge tone="neutral">{t(`type.${a.type}`)}</Badge>
                    <Link href={a.type === "job" ? `/jobs/${a.subject_id}` : `/offers/${a.subject_id}`} className="truncate font-bold hover:text-accent">
                      {title(a.title, a.title_en)}
                    </Link>
                  </p>
                  <p className="mt-0.5 text-sm text-muted">
                    {t("requested", { when: relativeTime(a.created_at, locale) })}
                    {a.requested_by && memberName.get(a.requested_by) ? ` · ${t("by", { name: memberName.get(a.requested_by) ?? "" })}` : ""}
                    {a.channels?.length ? ` · ${t("channels", { channels: a.channels.map(channelName).join(", ") })}` : ""}
                  </p>
                  {a.pay ? (
                    <p className="mt-1 flex items-center gap-2 text-sm font-semibold">
                      <Coins className="size-4" strokeWidth={1.75} aria-hidden />
                      {a.pay[locale]}
                    </p>
                  ) : null}
                  {a.reason ? <p className="mt-1 text-sm">{t.has(`reasons.${a.reason}`) ? t(`reasons.${a.reason}`) : a.reason}</p> : null}
                </div>
                <DecisionButtons type={a.type} subjectId={a.subject_id} />
              </li>
            ))}
          </ul>
        )}
      </Card>

      {data.stuck.length ? (
        <Card>
          <CardHeader title={t("stuck.title")} description={t("stuck.description")} icon={<TriangleAlert className="size-4" strokeWidth={1.75} />} />
          <ul className="divide-y divide-line">
            {data.stuck.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center justify-between gap-4 px-5 py-4">
                <div className="min-w-0">
                  <p className="flex flex-wrap items-center gap-2">
                    <Badge tone="neutral">{t(`type.${a.type}`)}</Badge>
                    <Link href={a.type === "job" ? `/jobs/${a.subject_id}` : `/offers/${a.subject_id}`} className="font-bold hover:underline">
                      {title(a.title, a.title_en)}
                    </Link>
                    {a.step ? <span className="text-sm text-muted">{a.step}</span> : null}
                  </p>
                  <p className="mt-0.5 text-sm text-muted">
                    {t("stuck.waitingFor", {
                      names: a.people
                        .filter((p) => !p.active && !p.decided)
                        .map((p) => p.name ?? t("reassign.unknown"))
                        .join(locale === "fa" ? "، " : ", "),
                    })}
                  </p>
                </div>
                <ReassignButton approvalId={a.id} people={a.people} />
              </li>
            ))}
          </ul>
        </Card>
      ) : null}

      <Card id="drafts" className="scroll-mt-24">
        <CardHeader title={t("drafts")} description={t("draftsHint")} icon={<Bot className="size-4" strokeWidth={1.75} />} action={data.drafts.length ? <Badge tone="copper">{formatNumber(data.drafts.length, locale)}</Badge> : null} />
        {data.drafts.length === 0 ? (
          <EmptyState art="spark" title={t("emptyDrafts")} className="py-10" />
        ) : (
          <ul className="divide-y divide-line">
            {data.drafts.map((d) => {
              const code = typeof d.payload.reason_code === "string" ? d.payload.reason_code : null;
              const rationale = typeof d.payload.rationale === "string" && d.payload.rationale.trim() ? d.payload.rationale : null;
              const byAgent = d.requested_by.type === "agent";
              const request = d.kind === "agent_request" ? { action: String(d.payload.action), values: (d.payload.values ?? {}) as Record<string, unknown>, names: (d.payload.names ?? {}) as Record<string, string>, page: typeof d.payload.page === "string" ? d.payload.page : "" } : null;
              const appLink = request?.page ? request.page : d.job_id && ["reject", "propose_reject", "automation_message"].includes(d.kind) ? `/jobs/${d.job_id}/pipeline?app=${d.subject_id}` : d.kind === "send_offer" ? `/offers/${d.subject_id}` : null;
              return (
                <li key={d.id} id={d.id} className="flex scroll-mt-24 flex-col gap-3 px-5 py-4 target:bg-surface-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="copper">{request ? t("kind.agent_request") : t.has(`kind.${d.kind}`) ? t(`kind.${d.kind}`) : d.kind}</Badge>
                    {d.irreversible ? <Badge tone="danger">{t("irreversible")}</Badge> : null}
                    <span className="font-bold">{request ? (t.has(`request.${request.action}`) ? t(`request.${request.action}`) : request.action) : (d.display_name ?? t("offerSubject"))}</span>
                    {d.job_title ? <span className="text-sm text-muted">· {title(d.job_title, d.job_title_en)}</span> : null}
                    <span className="ms-auto text-xs text-muted">{t("expires", { when: relativeTime(d.expires_at, locale) })}</span>
                  </div>
                  <p className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
                    <span className="inline-flex items-center gap-1">
                      {byAgent ? <Bot className="size-3.5" aria-hidden /> : <UserRound className="size-3.5" aria-hidden />}
                      {byAgent ? t("byAgent") : t("by", { name: memberName.get(d.requested_by.id) ?? d.requested_by.id })}
                    </span>
                    <span>{relativeTime(d.created_at, locale)}</span>
                    {code ? <span>{t("reason", { reason: reasonLabel.get(code) ?? code })}</span> : null}
                  </p>
                  {d.pay ? (
                    <p className="flex items-center gap-2 text-sm font-semibold">
                      <Coins className="size-4" strokeWidth={1.75} aria-hidden />
                      {d.pay[locale]}
                    </p>
                  ) : null}
                  {request ? <RequestValues values={request.values} names={request.names} /> : null}
                  {rationale ? (
                    <blockquote className="flex gap-2 rounded-xl border border-copper/25 bg-copper/5 p-3 text-sm leading-7">
                      <Quote className="mt-1 size-3.5 shrink-0 text-copper" aria-hidden />
                      <span>{rationale}</span>
                    </blockquote>
                  ) : null}
                  {d.message_preview ? (
                    <details className="rounded-xl bg-surface-2 px-4 py-3 text-sm">
                      <summary className="cursor-pointer font-medium">{t("messagePreview")}</summary>
                      <p className="mt-2 whitespace-pre-line text-muted">{d.message_preview}</p>
                    </details>
                  ) : null}
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <DraftButtons draftId={d.id} request={request !== null} />
                    {appLink ? (
                      <Link href={appLink} className="inline-flex items-center gap-1 text-sm font-semibold text-accent hover:underline">
                        {t(request ? "openPage" : "openApplication")}
                        <ExternalLink className="size-3.5" aria-hidden />
                      </Link>
                    ) : null}
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>

      <Card id="reviews" className="scroll-mt-24">
        <CardHeader title={rr("title")} description={rr("description")} icon={<Scale className="size-4" strokeWidth={1.75} />} action={openRequests.length ? <Badge tone="sky">{formatNumber(openRequests.length, locale)}</Badge> : null} />
        {openRequests.length === 0 ? (
          <EmptyState art="inbox" title={rr("empty")} className="py-10" />
        ) : (
          <ul className="divide-y divide-line">
            {openRequests.map((r) => {
              const overdue = r.overdue;
              const mine = r.reviewer_id === me.user.id;
              return (
                <li key={r.id} className="flex flex-col gap-3 px-5 py-4">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={r.status === "assigned" ? "violet" : "neutral"}>{rr(`status.${r.status}`)}</Badge>
                    {overdue ? <Badge tone="danger">{rr("overdue")}</Badge> : null}
                    <span className="font-bold">{r.display_name}</span>
                    <span className="text-sm text-muted">· {title(r.job_title, r.job_title_en)}</span>
                    <span className={cn("ms-auto text-xs", overdue ? "font-semibold text-danger-700 dark:text-red-copper" : "text-muted")}>
                      {rr("due", { when: formatDateTime(r.due_at, locale) })}
                    </span>
                  </div>
                  {r.reason ? (
                    <blockquote className="flex gap-2 rounded-xl bg-surface-2 p-3 text-sm leading-7">
                      <Quote className="mt-1 size-3.5 shrink-0 text-sky" aria-hidden />
                      <span>{r.reason}</span>
                    </blockquote>
                  ) : (
                    <p className="text-sm text-muted">{rr("noReason")}</p>
                  )}
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <p className="text-xs text-muted">
                      {r.reviewer_id ? rr("reviewerIs", { name: mine ? rr("you") : (memberName.get(r.reviewer_id) ?? r.reviewer_id) }) : rr("unassigned")}
                      {r.previous_decider_id ? ` · ${rr("decidedBy", { name: memberName.get(r.previous_decider_id) ?? r.previous_decider_id })}` : ""}
                    </p>
                    <div className="flex flex-wrap items-center gap-3">
                      <Link href={`/jobs/${r.job_id}/pipeline?app=${r.application_id}`} className="inline-flex items-center gap-1 text-sm font-semibold text-accent hover:underline">
                        {t("openApplication")}
                        <ExternalLink className="size-3.5" aria-hidden />
                      </Link>
                      <ReviewRequestActions
                        requestId={r.id}
                        reviewerId={r.reviewer_id}
                        previousDeciderId={r.previous_decider_id}
                        canAssign={canManage}
                        canResolve={mine || me.role === "owner" || me.role === "admin" || (!r.reviewer_id && canManage)}
                      />
                    </div>
                  </div>
                </li>
              );
            })}
          </ul>
        )}
      </Card>
    </div>
  );
}
