"use client";

import { Button } from "@resana/ui/button";
import { cn } from "@resana/ui/cn";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Select } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { useQuery } from "@tanstack/react-query";
import { X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

interface Reason {
  code: string;
  label_fa: string;
  label_en: string;
  candidate_facing: boolean;
}

export function RejectDialog({
  applicationId,
  displayName,
  open,
  onClose,
  onDone,
}: {
  applicationId: string;
  displayName: string;
  open: boolean;
  onClose: () => void;
  onDone: (result: { status: string; proposed?: boolean }) => void;
}) {
  const t = useTranslations("reject");
  const common = useTranslations("common");
  const locale = useLocale();
  const toast = useToast();
  const [reason, setReason] = useState("");
  const [send, setSend] = useState<"default" | "now" | "none">("default");
  const [channel, setChannel] = useState<"email" | "sms" | "both">("email");
  const [busy, setBusy] = useState(false);
  const reasons = useQuery({ queryKey: ["rejection-reasons"], queryFn: () => api<{ items: Reason[] }>("/v1/rejection-reasons"), enabled: open });

  async function submit() {
    setBusy(true);
    try {
      const res = await api<{ status?: string; proposed?: boolean; draft_id?: string }>(`/v1/applications/${applicationId}/reject`, {
        body: { reason_code: reason, send, channel },
      });
      toast.push({
        tone: "success",
        title: res.proposed ? t("proposed") : send === "default" ? t("scheduled") : t("rejected"),
        description: res.proposed ? t("proposedBody") : send === "default" ? t("scheduledBody") : undefined,
      });
      onDone({ status: res.status ?? "active", proposed: res.proposed });
      onClose();
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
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
      size="md"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}><X aria-hidden />
            {common("cancel")}
          </Button>
          <Button variant="danger" onClick={submit} loading={busy} disabled={!reason}>
            {send === "default" ? t("submitScheduled") : t("submit")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-5">
        <fieldset>
          <legend className="mb-2 text-sm font-medium">{t("reason")}</legend>
          <div className="grid gap-2 sm:grid-cols-2">
            {(reasons.data?.items ?? []).map((r) => (
              <label
                key={r.code}
                className={cn(
                  "flex cursor-pointer items-start gap-2.5 rounded-xl border p-3 text-sm transition-colors",
                  reason === r.code ? "border-red-copper/50 bg-red-copper/5" : "border-line hover:border-ink-400/50",
                )}
              >
                <input type="radio" name="reason" value={r.code} checked={reason === r.code} onChange={() => setReason(r.code)} className="mt-1 accent-red-copper" />
                <span>
                  <span className="block font-medium">{locale === "en" ? r.label_en : r.label_fa}</span>
                  {!r.candidate_facing ? <span className="block text-xs text-muted">{t("internal")}</span> : null}
                </span>
              </label>
            ))}
          </div>
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t("when")}>
            {(p) => (
              <Select {...p} value={send} onChange={(e) => setSend(e.target.value as typeof send)}>
                <option value="default">{t("sendDefault")}</option>
                <option value="now">{t("sendNow")}</option>
                <option value="none">{t("sendNone")}</option>
              </Select>
            )}
          </Field>
          <Field label={t("channel")}>
            {(p) => (
              <Select {...p} value={channel} onChange={(e) => setChannel(e.target.value as typeof channel)} disabled={send === "none"}>
                <option value="email">{t("email")}</option>
                <option value="sms">{t("sms")}</option>
                <option value="both">{t("both")}</option>
              </Select>
            )}
          </Field>
        </div>
        <p className="rounded-xl bg-surface-2 p-3 text-xs leading-6 text-muted">{t("note")}</p>
      </div>
    </Dialog>
  );
}
