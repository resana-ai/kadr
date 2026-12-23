"use client";

import { Button, buttonClass } from "@resana/ui/button";
import { Card, CardHeader } from "@resana/ui/card";
import { Dialog } from "@resana/ui/dialog";
import { formatDate, formatNumber, relativeTime } from "@resana/ui/jalali";
import { useToast } from "@resana/ui/toast";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, EyeOff, ListChecks, RotateCcw, Send, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { Link } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

export interface NextStep {
  key: string;
  kind: string;
  href: string;
  job: { title: string; title_en: string | null };
  person: string | null;
  count: number | null;
  date: string | null;
  interview_id: string | null;
}

export interface NextStepList {
  items: NextStep[];
  more: number;
}

export function NextSteps({ initial, jobId, applicationId }: { initial?: NextStepList; jobId?: string; applicationId?: string }) {
  const t = useTranslations("nextSteps");
  const locale = useLocale() as "fa" | "en";
  const toast = useToast();
  const [gone, setGone] = useState<string[]>([]);
  const [remind, setRemind] = useState<NextStep | null>(null);
  const [busy, setBusy] = useState(false);
  const query = new URLSearchParams();
  if (applicationId) query.set("application_id", applicationId);
  else if (jobId) query.set("job_id", jobId);
  const path = `/v1/me/next-steps${query.size ? `?${query}` : ""}`;
  const steps = useQuery({ queryKey: ["next-steps", jobId ?? null, applicationId ?? null], queryFn: () => api<NextStepList>(path), initialData: initial });

  const items = (steps.data?.items ?? []).filter((step) => !gone.includes(step.key));
  if (steps.isError) {
    return (
      <div role="alert" className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line px-4 py-3 text-sm">
        <span>{t("failed")}</span>
        <Button size="sm" variant="ghost" onClick={() => steps.refetch()}><RotateCcw aria-hidden />
          {t("again")}
        </Button>
      </div>
    );
  }
  if (!steps.data || (items.length === 0 && !remind)) return null;

  async function act(work: () => Promise<unknown>, key: string, done: string) {
    setBusy(true);
    try {
      await work();
      setGone((all) => [...all, key]);
      setRemind(null);
      toast.push({ tone: "success", title: done });
      void steps.refetch();
    } catch (error) {
      toast.push({ tone: "error", title: t("notDone"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  const words = (step: NextStep) => ({
    job: locale === "en" ? step.job.title_en || step.job.title : step.job.title,
    person: step.person ?? "",
    count: step.count ?? 0,
    amount: formatNumber(step.count ?? 0, locale),
    date: step.date ? formatDate(step.date, locale) : "",
    ago: step.date ? relativeTime(step.date, locale) : "",
  });

  return (
    <>
      <Card>
        <CardHeader title={t("title")} description={t("hint")} icon={<ListChecks className="size-5" strokeWidth={1.75} aria-hidden />} />
        <ul className="divide-y divide-line">
          {items.map((step) => (
            <li key={step.key} className="flex flex-col gap-3 px-5 py-4 sm:flex-row sm:items-center">
              <div className="min-w-0 flex-1">
                <p className="text-sm font-semibold">{t(`kinds.${step.kind}.title`, words(step))}</p>
                <p className="mt-1 text-pretty text-sm text-muted">{t(`kinds.${step.kind}.reason`, words(step))}</p>
              </div>
              <div className="flex shrink-0 flex-wrap items-center gap-2">
                <Button size="sm" variant="ghost" disabled={busy} onClick={() => act(() => api("/v1/me/next-steps/hide", { body: { key: step.key } }), step.key, t("hidden"))}><EyeOff aria-hidden />
                  {t("hide")}
                </Button>
                {step.interview_id ? (
                  <Button size="sm" variant="outline" disabled={busy} onClick={() => setRemind(step)} icon={<Send className="size-4" strokeWidth={1.75} aria-hidden />}>
                    {t(`kinds.${step.kind}.action`)}
                  </Button>
                ) : (
                  <Link href={step.href} className={buttonClass({ size: "sm", variant: "outline" })}>
                    {t(`kinds.${step.kind}.action`)}
                    <ArrowLeft className="size-4 ltr:rotate-180" aria-hidden />
                  </Link>
                )}
              </div>
            </li>
          ))}
        </ul>
        {steps.data.more > 0 ? <p className="border-t border-line px-5 py-3 text-xs text-muted">{t("more", { amount: formatNumber(steps.data.more, locale) })}</p> : null}
      </Card>
      <Dialog
        open={remind !== null}
        onClose={() => setRemind(null)}
        title={t("remindTitle")}
        description={remind ? t("remindBody", words(remind)) : undefined}
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setRemind(null)}><X aria-hidden />
              {t("cancel")}
            </Button>
            <Button
              variant="primary"
              loading={busy}
              onClick={() => remind && act(() => api(`/v1/interviews/${remind.interview_id}/remind`, { method: "POST" }), remind.key, t("reminded"))}
            >
              {t("remindSend")}
            </Button>
          </>
        }
      />
    </>
  );
}
