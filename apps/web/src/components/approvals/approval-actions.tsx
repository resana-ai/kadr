"use client";

import { Button } from "@resana/ui/button";
import { Dialog } from "@resana/ui/dialog";
import { Textarea } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { Check, MessageSquareWarning, Trash2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

export function DecisionButtons({ type, subjectId }: { type: "job" | "offer"; subjectId: string }) {
  const t = useTranslations("approvals");
  const toast = useToast();
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const base = type === "job" ? `/v1/jobs/${subjectId}` : `/v1/offers/${subjectId}`;

  async function decide(approve: boolean) {
    setBusy(true);
    try {
      await api(`${base}/${approve ? "approve" : "request-changes"}`, { method: "POST", body: { comment: approve ? null : reason.trim() || null } });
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
      <Button size="sm" variant="primary" loading={busy && !open} onClick={() => decide(true)} icon={<Check className="size-4" aria-hidden />}>
        {t("approve")}
      </Button>
      <Button size="sm" variant="outline" onClick={() => setOpen(true)} icon={<MessageSquareWarning className="size-4" strokeWidth={1.75} aria-hidden />}>
        {t("requestChanges")}
      </Button>
      <Dialog open={open} onClose={() => setOpen(false)} title={t("requestChanges")} size="sm">
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            void decide(false);
          }}
        >
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {t("reasonLabel")}
            <Textarea value={reason} onChange={(e) => setReason(e.target.value)} rows={3} required minLength={3} />
          </label>
          <Button type="submit" variant="primary" loading={busy} disabled={reason.trim().length < 3}>
            {t("requestChanges")}
          </Button>
        </form>
      </Dialog>
    </div>
  );
}

export function DraftButtons({ draftId, request = false }: { draftId: string; request?: boolean }) {
  const t = useTranslations("approvals");
  const toast = useToast();
  const router = useRouter();
  const [busy, setBusy] = useState<"execute" | "discard" | null>(null);

  async function run(action: "execute" | "discard") {
    setBusy(action);
    try {
      await api(`/v1/action-drafts/${draftId}/${action === "execute" && request ? "confirm" : action}`, { method: "POST", body: {} });
      toast.push({ tone: "success", title: t("done") });
      router.refresh();
    } catch (error) {
      toast.push({ tone: "error", title: t("failed"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-wrap gap-2">
      <Button size="sm" variant="primary" loading={busy === "execute"} disabled={busy !== null} onClick={() => run("execute")} icon={<Check className="size-4" aria-hidden />}>
        {t("execute")}
      </Button>
      <Button size="sm" variant="ghost" loading={busy === "discard"} disabled={busy !== null} onClick={() => run("discard")} icon={<Trash2 className="size-4" strokeWidth={1.75} aria-hidden />}>
        {t("discard")}
      </Button>
    </div>
  );
}
