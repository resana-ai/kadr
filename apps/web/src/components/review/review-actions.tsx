"use client";

import { Button } from "@resana/ui/button";
import { Dialog } from "@resana/ui/dialog";
import { Select, Textarea } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { Check, PencilLine } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

const BANDS = ["A", "B", "C", "insufficient"] as const;
const REASONS = ["evidence_misread", "evidence_missing", "criterion_not_relevant", "knockout_clarified", "other"] as const;

export function ReviewActions({ applicationId, band }: { applicationId: string; band: string | null }) {
  const t = useTranslations("reviewQueue");
  const bands = useTranslations("status.band");
  const toast = useToast();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [next, setNext] = useState<string>(band && band !== "A" ? "A" : "B");
  const [reason, setReason] = useState<(typeof REASONS)[number]>("evidence_misread");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(decision: "accept" | "override") {
    setBusy(true);
    try {
      await api(`/v1/applications/${applicationId}/screening/review`, {
        method: "POST",
        body: decision === "accept" ? { decision } : { decision, band: next, reason_code: reason, note: note.trim() || null },
      });
      toast.push({ tone: "success", title: t("done") });
      setOpen(false);
      router.refresh();
    } catch (error) {
      toast.push({ tone: "error", title: t("failed"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-wrap gap-2">
      <Button size="sm" variant="primary" loading={busy && !open} disabled={!band} onClick={() => submit("accept")} icon={<Check className="size-4" aria-hidden />}>
        {t("accept")}
      </Button>
      <Button size="sm" variant="outline" onClick={() => setOpen(true)} icon={<PencilLine className="size-4" strokeWidth={1.75} aria-hidden />}>
        {t("override")}
      </Button>
      <Dialog open={open} onClose={() => setOpen(false)} title={t("overrideTitle")} size="sm">
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            void submit("override");
          }}
        >
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("newBand")}
            <Select value={next} onChange={(e) => setNext(e.target.value)}>
              {BANDS.map((b) => (
                <option key={b} value={b}>
                  {b === "insufficient" ? bands("insufficient") : b}
                </option>
              ))}
            </Select>
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("reason")}
            <Select value={reason} onChange={(e) => setReason(e.target.value as (typeof REASONS)[number])}>
              {REASONS.map((r) => (
                <option key={r} value={r}>
                  {t(`reasons.${r}`)}
                </option>
              ))}
            </Select>
          </label>
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("note")}
            <Textarea value={note} onChange={(e) => setNote(e.target.value)} rows={3} maxLength={2000} />
          </label>
          <Button type="submit" variant="primary" loading={busy}>
            {t("save")}
          </Button>
        </form>
      </Dialog>
    </div>
  );
}
