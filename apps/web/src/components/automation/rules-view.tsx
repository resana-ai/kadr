"use client";

import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card, CardHeader } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { EmptyState, ErrorState, Skeleton } from "@resana/ui/feedback";
import { Switch } from "@resana/ui/input";
import { formatDateTime, formatNumber } from "@resana/ui/jalali";
import { useToast } from "@resana/ui/toast";
import { useQuery } from "@tanstack/react-query";
import { History, Pencil, Plus, Trash2, Workflow } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { useSave } from "@/components/settings/use-save";
import { Link, useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import { stageName } from "@/lib/format";
import { RuleEditor } from "./rule-editor";
import { type AutomationRule, type RuleOptions, type RuleRun, specOf } from "./types";

function useWhen(options: RuleOptions | null) {
  const t = useTranslations("automation");
  const locale = useLocale() as "fa" | "en";
  return (rule: AutomationRule) => {
    const stage = options?.stages.find((s) => s.id === rule.stage_id);
    const parts = [t(`triggers.${rule.trigger}`)];
    if (stage) parts.push(stageName(stage, locale));
    if (rule.after_hours) parts.push(rule.after_hours % 24 === 0 ? t("afterDays", { count: rule.after_hours / 24 }) : t("afterHours", { count: rule.after_hours }));
    if (rule.conditions.length) parts.push(t("conditionCount", { count: rule.conditions.length }));
    return parts.join(" · ");
  };
}

function Runs({ jobId }: { jobId: string | null }) {
  const t = useTranslations("automation");
  const locale = useLocale() as "fa" | "en";
  const runs = useQuery({ queryKey: ["automation-runs", jobId], queryFn: () => api<{ items: RuleRun[] }>(`/v1/automation-runs?limit=50${jobId ? `&job_id=${jobId}` : ""}`) });
  if (runs.isLoading) return <Skeleton className="m-5 h-40" />;
  if (runs.error) return <ErrorState title={t("runsFailed")} description={runs.error.message} />;
  const items = runs.data?.items ?? [];
  if (!items.length) return <EmptyState title={t("noRuns")} description={t("noRunsHint")} />;
  return (
    <ul className="divide-y divide-line">
      {items.map((run) => (
        <li key={run.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-sm">
          <div className="min-w-0">
            <p>
              <Link href={`/jobs/${run.job_id}/pipeline?app=${run.application_id}`} className="font-semibold hover:underline">
                {run.name}
              </Link>
              <span className="text-muted"> · {run.rule_name ?? t("deletedRule")}</span>
            </p>
            <p className="mt-0.5 text-xs text-muted">
              {run.results
                .map((r) => String(r.type ?? r.action ?? ""))
                .filter(Boolean)
                .map((type) => (t.has(`actions.${type}`) ? t(`actions.${type}`) : type))
                .join(" · ") || run.error}
            </p>
          </div>
          <span className="flex items-center gap-2 text-xs text-muted">
            {formatDateTime(run.at, locale)}
            <Badge tone={run.status === "failed" ? "danger" : run.status === "done" ? "success" : "neutral"}>{t.has(`status.${run.status}`) ? t(`status.${run.status}`) : run.status}</Badge>
          </span>
        </li>
      ))}
    </ul>
  );
}

export function RulesView({ rules, options, jobId, canEdit, title }: { rules: AutomationRule[]; options: RuleOptions | null; jobId: string | null; canEdit: boolean; title?: string }) {
  const t = useTranslations("automation");
  const locale = useLocale() as "fa" | "en";
  const router = useRouter();
  const toast = useToast();
  const { run } = useSave();
  const when = useWhen(options);
  const [editing, setEditing] = useState<AutomationRule | "new" | null>(null);
  const [confirming, setConfirming] = useState<string | null>(null);

  async function toggle(rule: AutomationRule, enabled: boolean) {
    try {
      await api(`/v1/automation-rules/${rule.id}`, { method: "PATCH", body: { ...specOf(rule), enabled } });
      router.refresh();
    } catch (error) {
      toast.push({ tone: "error", title: t("toggleFailed"), description: error instanceof ApiError ? error.message : undefined });
    }
  }

  async function remove(rule: AutomationRule) {
    const done = await run(async () => {
      await api(`/v1/automation-rules/${rule.id}`, { method: "DELETE" });
      return true;
    }, t("deleted"));
    setConfirming(null);
    if (done) router.refresh();
  }

  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader
          title={title ?? t("title")}
          description={jobId ? t("descriptionJob") : t("description")}
          icon={<Workflow className="size-5" strokeWidth={1.75} aria-hidden />}
          action={
            canEdit && options ? (
              <Button size="sm" variant="primary" onClick={() => setEditing("new")} icon={<Plus className="size-4" aria-hidden />}>
                {t("new")}
              </Button>
            ) : null
          }
        />
        {rules.length === 0 ? (
          <EmptyState title={t("empty")} description={t("emptyHint")} />
        ) : (
          <ul className="divide-y divide-line">
            {rules.map((rule) => {
              const mine = canEdit && rule.job_id === jobId;
              return (
                <li key={rule.id} className={cn("flex flex-wrap items-center gap-4 px-5 py-4", !rule.enabled && "opacity-70")}>
                  <div className="min-w-0 flex-1 basis-64">
                    <p className="font-semibold">
                      {rule.name || t(`triggers.${rule.trigger}`)}
                      {jobId && !rule.job_id ? <Badge className="ms-2">{t("company")}</Badge> : null}
                      {rule.approval ? <Badge className="ms-2">{t("waits")}</Badge> : null}
                    </p>
                    <p className="mt-1 text-sm text-muted">{when(rule)}</p>
                    <p className="mt-1 text-sm">
                      {rule.actions.map((a) => `${t(`actions.${a.type}`)}${a.tag ? ` (${a.tag})` : ""}`).join(locale === "fa" ? "، " : ", ")}
                    </p>
                    <p className="mt-1 text-xs text-muted">{rule.runs && rule.last_run_at ? t("ran", { count: rule.runs, when: formatDateTime(rule.last_run_at, locale) }) : t("neverRan")}</p>
                  </div>
                  {mine ? (
                    <div className="flex items-center gap-2">
                      <Switch checked={rule.enabled} onChange={(on) => void toggle(rule, on)} label={t("enabled")} />
                      <Button size="sm" variant="ghost" aria-label={t("edit")} onClick={() => setEditing(rule)} icon={<Pencil className="size-4" aria-hidden />} />
                      {confirming === rule.id ? (
                        <Button size="sm" variant="danger" onClick={() => void remove(rule)}><Trash2 aria-hidden />
                          {t("confirmDelete")}
                        </Button>
                      ) : (
                        <Button size="sm" variant="ghost" aria-label={t("delete")} onClick={() => setConfirming(rule.id)} icon={<Trash2 className="size-4" aria-hidden />} />
                      )}
                    </div>
                  ) : (
                    <Badge tone={rule.enabled ? "success" : "neutral"}>{rule.enabled ? t("on") : t("off")}</Badge>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </Card>
      <Card>
        <CardHeader title={t("runs")} description={t("runsHint", { count: formatNumber(50, locale) })} icon={<History className="size-5" strokeWidth={1.75} aria-hidden />} />
        <Runs jobId={jobId} />
      </Card>
      {editing && options ? <RuleEditor key={editing === "new" ? "new" : editing.id} rule={editing === "new" ? null : editing} jobId={jobId} options={options} onClose={() => setEditing(null)} /> : null}
    </div>
  );
}
