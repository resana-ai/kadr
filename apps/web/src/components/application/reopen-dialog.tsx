"use client";

import { Button } from "@resana/ui/button";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Select, Textarea } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { RotateCcw, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import { stageName } from "@/lib/format";

export function ReopenDialog({
  applicationId,
  displayName,
  stages,
  notified,
  open,
  onClose,
  onDone,
}: {
  applicationId: string;
  displayName: string;
  stages: { id: string; name: string; name_en?: string | null; category: string }[];
  notified: boolean;
  open: boolean;
  onClose: () => void;
  onDone: () => void;
}) {
  const t = useTranslations("reopen");
  const common = useTranslations("common");
  const cats = useTranslations("stageCategory");
  const locale = useLocale();
  const toast = useToast();
  const active = stages.filter((s) => !["hired", "rejected"].includes(s.category));
  const [stage, setStage] = useState("");
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const chosen = stage || active.find((s) => s.category === "screen")?.id || active[0]?.id || "";
  const needsMessage = notified && message.trim().length < 10;

  async function submit() {
    setBusy(true);
    try {
      await api(`/v1/applications/${applicationId}/reopen`, {
        body: { stage_id: chosen || null, message_body: message.trim() ? message.trim() : null },
      });
      toast.push({ tone: "success", title: t("done", { name: displayName }) });
      onDone();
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
      description={notified ? t("notified") : t("description")}
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}><X aria-hidden />
            {common("cancel")}
          </Button>
          <Button variant="primary" onClick={submit} loading={busy} disabled={!chosen || needsMessage} icon={<RotateCcw className="size-4" aria-hidden />}>
            {t("submit")}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        <Field label={t("stage")}>
          {(p) => (
            <Select {...p} value={chosen} onChange={(e) => setStage(e.target.value)}>
              {active.map((s) => (
                <option key={s.id} value={s.id}>
                  {stageName(s, locale)} · {cats(s.category)}
                </option>
              ))}
            </Select>
          )}
        </Field>
        <Field label={t("message")} hint={notified ? t("messageRequired") : t("messageOptional")} required={notified}>
          {(p) => <Textarea {...p} rows={4} value={message} onChange={(e) => setMessage(e.target.value)} placeholder={t("placeholder")} />}
        </Field>
      </div>
    </Dialog>
  );
}
