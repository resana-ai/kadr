"use client";

import { Button } from "@resana/ui/button";
import { Dialog } from "@resana/ui/dialog";
import { Textarea } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { Check, MessageSquareWarning, Send, Undo2, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import type { OfferItem } from "@/lib/types";

type Action = "submit" | "approve" | "request-changes" | "send" | "withdraw" | "accepted" | "declined";

export function OfferActions({ offer, canManage }: { offer: OfferItem; canManage: boolean }) {
  const t = useTranslations("offers.detail");
  const toast = useToast();
  const router = useRouter();
  const [dialog, setDialog] = useState<Action | null>(null);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);

  async function run(action: Action) {
    setBusy(true);
    try {
      const path = action === "accepted" || action === "declined" ? "record-response" : action;
      const body =
        action === "approve" || action === "request-changes"
          ? { comment: text.trim() || null }
          : action === "withdraw"
            ? { reason: text.trim() || null }
            : action === "accepted" || action === "declined"
              ? { response: action, evidence: text.trim() }
              : action === "send"
                ? { channels: ["email", "sms"] }
                : {};
      await api(`/v1/offers/${offer.id}/${path}`, { method: "POST", body });
      toast.push({ tone: "success", title: t("done") });
      setDialog(null);
      setText("");
      router.refresh();
    } catch (error) {
      toast.push({ tone: "error", title: t("failed"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  const needsText = dialog === "request-changes" || dialog === "withdraw" || dialog === "accepted" || dialog === "declined" || dialog === "approve";
  const textLabel = dialog === "accepted" || dialog === "declined" ? t("evidence") : dialog === "withdraw" ? t("reason") : t("comment");
  const textRequired = dialog === "accepted" || dialog === "declined";

  return (
    <div className="flex flex-wrap gap-2">
      {canManage && offer.status === "draft" ? (
        <Button variant="primary" onClick={() => run("submit")} loading={busy} icon={<Send className="size-4" aria-hidden />}>
          {t("submit")}
        </Button>
      ) : null}
      {offer.approval?.can_decide ? (
        <>
          <Button variant="primary" onClick={() => setDialog("approve")} icon={<Check className="size-4" aria-hidden />}>
            {t("approve")}
          </Button>
          <Button variant="outline" onClick={() => setDialog("request-changes")} icon={<MessageSquareWarning className="size-4" strokeWidth={1.75} aria-hidden />}>
            {t("requestChanges")}
          </Button>
        </>
      ) : null}
      {canManage && offer.status === "approved" ? (
        <Button variant="primary" onClick={() => run("send")} loading={busy} icon={<Send className="size-4" aria-hidden />}>
          {t("send")}
        </Button>
      ) : null}
      {canManage && offer.status === "sent" ? (
        <>
          <Button variant="outline" onClick={() => setDialog("accepted")}><Check aria-hidden />
            {t("recordAccepted")}
          </Button>
          <Button variant="ghost" onClick={() => setDialog("declined")}><X aria-hidden />
            {t("recordDeclined")}
          </Button>
        </>
      ) : null}
      {canManage && ["draft", "pending_approval", "approved", "sent"].includes(offer.status) ? (
        <Button variant="ghost" onClick={() => setDialog("withdraw")} icon={<Undo2 className="size-4" strokeWidth={1.75} aria-hidden />}>
          {t("withdraw")}
        </Button>
      ) : null}
      <Dialog
        open={dialog !== null && needsText}
        onClose={() => setDialog(null)}
        title={dialog ? t(dialog === "accepted" ? "recordAccepted" : dialog === "declined" ? "recordDeclined" : dialog === "request-changes" ? "requestChanges" : dialog) : ""}
        size="sm"
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (dialog) void run(dialog);
          }}
          className="flex flex-col gap-4"
        >
          {dialog === "withdraw" ? <p className="text-sm text-muted">{t("withdrawConfirm")}</p> : null}
          <label className="flex flex-col gap-1.5 text-sm font-medium">
            {textLabel}
            <Textarea value={text} onChange={(e) => setText(e.target.value)} rows={3} minLength={textRequired ? 5 : undefined} required={textRequired} />
          </label>
          <Button type="submit" variant={dialog === "withdraw" ? "danger" : "primary"} loading={busy} disabled={textRequired && text.trim().length < 5}>
            {dialog ? t(dialog === "accepted" ? "recordAccepted" : dialog === "declined" ? "recordDeclined" : dialog === "request-changes" ? "requestChanges" : dialog) : null}
          </Button>
        </form>
      </Dialog>
    </div>
  );
}
