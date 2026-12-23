"use client";

import { Button } from "@resana/ui/button";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Switch } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { ArrowLeftRight, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { JobPicker } from "@/components/job-picker";
import type { Found } from "@/components/record-picker";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

export function TransferDialog({
  applicationId,
  currentJobId,
  displayName,
  open,
  onClose,
  onDone,
}: {
  applicationId: string;
  currentJobId: string;
  displayName: string;
  open: boolean;
  onClose: () => void;
  onDone: (jobId: string) => void;
}) {
  const t = useTranslations("transfer");
  const common = useTranslations("common");
  const toast = useToast();
  const [target, setTarget] = useState<Found | null>(null);
  const [rescreen, setRescreen] = useState(true);
  const [busy, setBusy] = useState(false);

  async function submit() {
    if (!target) return;
    setBusy(true);
    try {
      await api(`/v1/applications/${applicationId}/transfer`, { body: { to_job_id: target.id, rescreen } });
      toast.push({ tone: "success", title: t("done", { name: displayName, job: target.label }) });
      onDone(target.id);
      onClose();
    } catch (error) {
      const existing = error instanceof ApiError && error.problem.code === "KADR_DUPLICATE_APPLICATION";
      toast.push({ tone: "error", title: existing ? t(error.problem.same_contact === true ? "sameContact" : "duplicate") : common("errorTitle"), description: error instanceof ApiError && !existing ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title={t("title", { name: displayName })}
      description={t("description")}
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}><X aria-hidden />
            {common("cancel")}
          </Button>
          <Button variant="primary" onClick={submit} loading={busy} disabled={!target} icon={<ArrowLeftRight className="size-4" aria-hidden />}>
            {t("submit")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <Field label={t("job")}>
          {(p) => (
            <JobPicker {...p} label={t("job")} placeholder={t("choose")} status="open,paused,draft" without={currentJobId} onPick={setTarget} />
          )}
        </Field>
        <label className="flex items-start justify-between gap-4 rounded-xl border border-line p-3 text-sm">
          <span>
            <span className="block font-semibold">{t("rescreen")}</span>
            <span className="mt-0.5 block text-xs text-muted">{t("rescreenHint")}</span>
          </span>
          <Switch checked={rescreen} onChange={setRescreen} label={t("rescreen")} />
        </label>
      </div>
    </Dialog>
  );
}
