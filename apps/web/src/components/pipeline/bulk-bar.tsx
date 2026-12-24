"use client";

import { Button, buttonClass } from "@resana/ui/button";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Input, Select, Textarea } from "@resana/ui/input";
import { formatNumber } from "@resana/ui/jalali";
import { useToast } from "@resana/ui/toast";
import { useQuery } from "@tanstack/react-query";
import { ArrowRightLeft, Download, Mail, Scale, Tag, UserCheck, X, XCircle } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { MoveReview } from "@/components/pipeline/move-review";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

type Action = "move" | "tag" | "assign" | "message" | "reject";

interface BulkResult {
  id: string;
  total: number;
  succeeded: number;
  failed: number;
  results: { application_id: string; ok: boolean; detail?: string }[];
}

interface Reason {
  code: string;
  label_fa: string;
  label_en: string;
}

const KINDS = ["reviewing", "invite", "still_reviewing", "custom"] as const;

export async function exportApplications(jobId: string, applicationIds: string[]): Promise<number> {
  const res = await api<{ id: string; row_count: number }>("/v1/exports", {
    body: { kind: "applications_csv", filters: applicationIds.length ? { job_id: jobId, application_ids: applicationIds } : { job_id: jobId } },
  });
  const link = document.createElement("a");
  link.href = `/api/kadr/v1/exports/${res.id}/download`;
  link.rel = "noopener";
  document.body.append(link);
  link.click();
  link.remove();
  return res.row_count;
}

export function BulkBar({
  jobId,
  selected,
  names,
  stages,
  team,
  canExport,
  onDone,
  onClear,
}: {
  jobId: string;
  selected: string[];
  names: ReadonlyMap<string, string>;
  stages: { id: string; name: string; category: string }[];
  team: { user_id: string; name: string }[];
  canExport: boolean;
  onDone: () => void;
  onClear: () => void;
}) {
  const t = useTranslations("bulk");
  const common = useTranslations("common");
  const compare = useTranslations("compare");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const [dialog, setDialog] = useState<Exclude<Action, "move"> | null>(null);
  const [busy, setBusy] = useState(false);
  const [moving, setMoving] = useState(false);
  const [tags, setTags] = useState("");
  const [owner, setOwner] = useState("");
  const [kind, setKind] = useState<(typeof KINDS)[number]>("reviewing");
  const [channels, setChannels] = useState<"email" | "sms" | "both">("email");
  const [subject, setSubject] = useState("");
  const [body, setBody] = useState("");
  const [reason, setReason] = useState("");
  const [confirm, setConfirm] = useState("");
  const reasons = useQuery({
    queryKey: ["rejection-reasons"],
    queryFn: () => api<{ items: Reason[] }>("/v1/rejection-reasons"),
    enabled: dialog === "reject",
  });
  const count = selected.length;

  async function run(action: Action, params: Record<string, unknown>, confirmCount?: number) {
    setBusy(true);
    try {
      const res = await api<BulkResult>("/v1/applications/bulk", {
        body: { action, application_ids: selected, params, confirm_count: confirmCount ?? null },
      });
      if (res.failed) {
        const first = res.results.find((r) => !r.ok)?.detail;
        toast.push({ tone: "error", title: t("partial", { ok: res.succeeded, total: res.total }), description: first ?? undefined });
      } else {
        toast.push({ tone: "success", title: t("done", { count: res.succeeded }) });
      }
      setDialog(null);
      onDone();
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  async function exportCsv() {
    setBusy(true);
    try {
      const rows = await exportApplications(jobId, selected);
      toast.push({ tone: "success", title: t("exported", { count: formatNumber(rows, locale) }) });
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  const actions: { key: Action; icon: typeof Tag; tone?: "danger" }[] = [
    { key: "move", icon: ArrowRightLeft },
    { key: "tag", icon: Tag },
    { key: "assign", icon: UserCheck },
    { key: "message", icon: Mail },
    { key: "reject", icon: XCircle, tone: "danger" },
  ];

  return (
    <>
      <div role="toolbar" aria-label={t("toolbar")} className="surface-card sticky bottom-4 z-20 flex flex-wrap items-center gap-2 px-4 py-3 shadow-[var(--shadow-soft)]">
        <span className="me-2 text-sm font-bold" aria-live="polite">
          {t("selected", { count: formatNumber(count, locale) })}
        </span>
        {count > 500 && <span role="alert" className="text-sm">{t("limit")}</span>}
        {actions.map(({ key, icon: Icon, tone }) => (
          <Button key={key} size="sm" disabled={count > 500} variant={tone === "danger" ? "danger" : "outline"} onClick={() => key === "move" ? setMoving(true) : setDialog(key)} icon={<Icon className="size-4" strokeWidth={1.75} aria-hidden />}>
            {t(`actions.${key}`)}
          </Button>
        ))}
        {count >= 2 && count <= 4 ? (
          <Link href={`/jobs/${jobId}/compare?ids=${selected.join(",")}`} className={buttonClass({ variant: "outline", size: "sm" })}>
            <Scale className="size-4" strokeWidth={1.75} aria-hidden />
            {compare("bulk")}
          </Link>
        ) : null}
        {canExport ? (
          <Button size="sm" variant="ghost" onClick={exportCsv} loading={busy && dialog === null} icon={<Download className="size-4" strokeWidth={1.75} aria-hidden />}>
            {t("export")}
          </Button>
        ) : null}
        <Button size="sm" variant="ghost" className="ms-auto" onClick={onClear} icon={<X className="size-4" strokeWidth={1.75} aria-hidden />}>
          {t("clear")}
        </Button>
      </div>

      {moving && (
        <MoveReview
          jobId={jobId}
          stages={stages}
          selected={selected}
          names={names}
          onCancel={() => setMoving(false)}
          onDone={onDone}
        />
      )}
      <Dialog
        open={dialog !== null}
        onClose={() => setDialog(null)}
        title={dialog ? t(`titles.${dialog}`, { count }) : ""}
        size="md"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDialog(null)}><X aria-hidden />
              {common("cancel")}
            </Button>
            <Button
              variant={dialog === "reject" ? "danger" : "primary"}
              loading={busy}
              disabled={
                (dialog === "tag" && !tags.trim()) ||
                (dialog === "assign" && !owner) ||
                (dialog === "message" && kind === "custom" && !body.trim()) ||
                (dialog === "reject" && (!reason || Number(confirm) !== count))
              }
              onClick={() => {
                if (dialog === "tag") void run("tag", { add: tags.split(/[,،]/).map((x) => x.trim()).filter(Boolean) });
                if (dialog === "assign") void run("assign", { owner_id: owner });
                if (dialog === "message")
                  void run("message", {
                    kind,
                    channels: channels === "both" ? ["email", "sms"] : [channels],
                    subject: kind === "custom" ? subject || null : null,
                    body: kind === "custom" ? body : null,
                  });
                if (dialog === "reject") void run("reject", { reason_code: reason, send: "default", channel: channels }, count);
              }}
            >
              {dialog ? t(`confirm.${dialog}`, { count }) : ""}
            </Button>
          </>
        }
      >
        {dialog === "tag" ? (
          <Field label={t("tags")} hint={t("tagsHint")}>
            {(p) => <Input {...p} value={tags} onChange={(e) => setTags(e.target.value)} />}
          </Field>
        ) : null}
        {dialog === "assign" ? (
          <Field label={t("owner")}>
            {(p) => (
              <Select {...p} value={owner} onChange={(e) => setOwner(e.target.value)}>
                <option value="">{t("chooseOwner")}</option>
                {team.map((m) => (
                  <option key={m.user_id} value={m.user_id}>
                    {m.name}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        ) : null}
        {dialog === "message" ? (
          <div className="flex flex-col gap-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label={t("kind")}>
                {(p) => (
                  <Select {...p} value={kind} onChange={(e) => setKind(e.target.value as typeof kind)}>
                    {KINDS.map((k) => (
                      <option key={k} value={k}>
                        {t(`kinds.${k}`)}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
              <Field label={t("channel")}>
                {(p) => (
                  <Select {...p} value={channels} onChange={(e) => setChannels(e.target.value as typeof channels)}>
                    <option value="email">{t("channels.email")}</option>
                    <option value="sms">{t("channels.sms")}</option>
                    <option value="both">{t("channels.both")}</option>
                  </Select>
                )}
              </Field>
            </div>
            {kind === "custom" ? (
              <>
                <Field label={t("subject")}>{(p) => <Input {...p} value={subject} onChange={(e) => setSubject(e.target.value)} />}</Field>
                <Field label={t("body")} hint={t("bodyHint", { example: "{{ candidate.first_name }}" })}>
                  {(p) => <Textarea {...p} rows={6} value={body} onChange={(e) => setBody(e.target.value)} />}
                </Field>
              </>
            ) : (
              <p className="text-sm text-muted">{t("templateNote")}</p>
            )}
          </div>
        ) : null}
        {dialog === "reject" ? (
          <div className="flex flex-col gap-4">
            <Field label={t("reason")}>
              {(p) => (
                <Select {...p} value={reason} onChange={(e) => setReason(e.target.value)}>
                  <option value="">{t("chooseReason")}</option>
                  {(reasons.data?.items ?? []).map((r) => (
                    <option key={r.code} value={r.code}>
                      {locale === "en" ? r.label_en : r.label_fa}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            <Field label={t("channel")}>
              {(p) => (
                <Select {...p} value={channels} onChange={(e) => setChannels(e.target.value as typeof channels)}>
                  <option value="email">{t("channels.email")}</option>
                  <option value="sms">{t("channels.sms")}</option>
                  <option value="both">{t("channels.both")}</option>
                </Select>
              )}
            </Field>
            <Field label={t("typeCount", { count })} hint={t("rejectNote")}>
              {(p) => <Input {...p} inputMode="numeric" dir="ltr" value={confirm} onChange={(e) => setConfirm(e.target.value.replace(/[۰-۹]/g, (d) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(d))))} />}
            </Field>
          </div>
        ) : null}
      </Dialog>
    </>
  );
}
