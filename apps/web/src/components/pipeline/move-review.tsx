"use client";

import { Button } from "@resana/ui/button";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Select } from "@resana/ui/input";
import { formatNumber } from "@resana/ui/jalali";
import { useQuery } from "@tanstack/react-query";
import { ArrowRightLeft, CheckCircle2, CircleAlert } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { api } from "@/lib/api/browser";

type Row = { application_id: string; ok: boolean; version?: number; error?: string };
type Receipt = { id: string; succeeded: number; results: Row[] };

export function MoveReview({
  jobId, selected, stages, names, onCancel, onDone,
}: {
  jobId: string;
  selected: string[];
  stages: { id: string; name: string; category: string }[];
  names: ReadonlyMap<string, string>;
  onCancel: () => void;
  onDone: () => void;
}) {
  const t = useTranslations("bulk");
  const common = useTranslations("common");
  const locale = useLocale() as "fa" | "en";
  const [target, setTarget] = useState("");
  const [busy, setBusy] = useState(false);
  const [failed, setFailed] = useState(false);
  const [receipt, setReceipt] = useState<Receipt | null>(null);
  const preview = useQuery({
    queryKey: ["move-review", jobId, target, selected],
    queryFn: () => api<{ results: Row[] }>("/v1/applications/bulk/preview", {
      body: { job_id: jobId, to_stage_id: target, application_ids: selected },
    }),
    enabled: Boolean(target) && !receipt && !busy,
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
  });
  const rows = preview.data?.results ?? [];
  const eligible = rows.filter(row => row.ok && row.version !== undefined);
  const excluded = rows.filter(row => !row.ok);
  const destination = stages.find(s => s.id === target)?.name ?? "";
  const total = (value: number) => formatNumber(value, locale);
  const details = receipt ? [...receipt.results, ...excluded] : [...excluded, ...eligible];

  function reason(error?: string) {
    switch (error) {
      case "already-in-stage": return t("alreadyThere");
      case "inactive": return t("inactive");
      case "application-changed": return t("changed");
      default: return t("unavailable");
    }
  }

  async function commit() {
    if (busy || !eligible.length || receipt) return;
    setBusy(true);
    setFailed(false);
    try {
      const result = await api<Receipt>("/v1/applications/bulk", {
        body: {
          action: "move",
          application_ids: eligible.map(row => row.application_id),
          params: {
            job_id: jobId,
            to_stage_id: target,
            expected_versions: Object.fromEntries(eligible.map(row => [row.application_id, row.version])),
          },
          confirm_count: eligible.length,
        },
      });
      setReceipt(result);
    } catch {
      setFailed(true);
    } finally {
      setBusy(false);
    }
  }

  const close = receipt ? onDone : onCancel;
  return (
    <Dialog
      open
      onClose={() => { if (!busy) close(); }}
      title={receipt ? t("receipt") : t("titles.move", { count: selected.length })}
      closeLabel={common("close")}
      size="md"
      footer={
        <>
          <Button variant="ghost" disabled={busy} onClick={close}>{receipt ? common("close") : common("cancel")}</Button>
          {!receipt && (
            <Button
              icon={<ArrowRightLeft aria-hidden className="size-4" />}
              onClick={commit}
              disabled={!eligible.length || preview.isFetching || preview.isError || busy}
              loading={busy}
            >
              {t("confirm.move", { count: eligible.length })}
            </Button>
          )}
        </>
      }
    >
      <div className="flex flex-col gap-4">
        {!receipt && (
          <Field label={t("stage")}>
            {(props) => (
              <Select {...props} value={target} disabled={busy} onChange={e => { setTarget(e.target.value); setFailed(false); }}>
                <option value="">{t("chooseStage")}</option>
                {stages.filter(s => !["hired", "rejected"].includes(s.category)).map(s => (
                  <option key={s.id} value={s.id}>{s.name}</option>
                ))}
              </Select>
            )}
          </Field>
        )}
        <div aria-live="polite" className="text-sm">
          {preview.isFetching && !receipt ? t("checking") : null}
          {failed || preview.isError ? (
            <div role="alert" className="flex flex-wrap items-center justify-between gap-2">
              {common("errorTitle")}
              <Button variant="outline" size="sm" onClick={() => { setFailed(false); void preview.refetch(); }}>{t("reviewAgain")}</Button>
            </div>
          ) : null}
          {details.length > 0 && !preview.isFetching && (
            <p className="font-semibold">
              {t(receipt ? "movedTo" : "eligible", {
                count: total(receipt?.succeeded ?? eligible.length),
                excluded: total(details.length - (receipt?.succeeded ?? eligible.length)),
                stage: destination,
              })}
            </p>
          )}
        </div>
        {details.length > 0 && (
          <ul className="max-h-[40vh] divide-y divide-line overflow-y-auto rounded-xl border border-line px-3">
            {details.map(row => (
              <li key={row.application_id} className="flex flex-wrap items-center justify-between gap-2 py-3 text-sm">
                <span className="flex min-w-0 items-center gap-2">
                  {row.ok ? <CheckCircle2 aria-hidden className="size-4 shrink-0" /> : <CircleAlert aria-hidden className="size-4 shrink-0" />}
                  <bdi className="font-medium [overflow-wrap:anywhere]">{names.get(row.application_id) ?? t("unavailable")}</bdi>
                </span>
                <span className="text-xs text-muted">{row.ok ? t(receipt ? "moved" : "ready") : reason(row.error)}</span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Dialog>
  );
}
