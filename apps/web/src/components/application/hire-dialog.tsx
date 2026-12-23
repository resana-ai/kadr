"use client";

import { Button } from "@resana/ui/button";
import { DatePicker } from "@resana/ui/date-picker";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { useToast } from "@resana/ui/toast";
import { X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

export function HireDialog({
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
  onDone: () => void;
}) {
  const t = useTranslations("hire");
  const locale = useLocale() as "en" | "fa";
  const common = useTranslations("common");
  const toast = useToast();
  const [date, setDate] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit() {
    if (!date) return;
    setBusy(true);
    try {
      await api(`/v1/applications/${applicationId}/hire`, { body: { start_date: date } });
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
      description={t("description")}
      size="sm"
      footer={
        <>
          <Button variant="ghost" onClick={onClose}><X aria-hidden />
            {common("cancel")}
          </Button>
          <Button variant="primary" onClick={submit} loading={busy} disabled={!date}>
            {t("submit")}
          </Button>
        </>
      }
    >
      <Field label={t("startDate")}>{(p) => <DatePicker locale={locale} id={p.id} value={date} onChange={setDate} label={t("startDate")} />}</Field>
    </Dialog>
  );
}
