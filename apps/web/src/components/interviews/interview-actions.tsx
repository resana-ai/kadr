"use client";

import { Button } from "@resana/ui/button";
import { Dialog } from "@resana/ui/dialog";
import { useToast } from "@resana/ui/toast";
import { CalendarX2, Undo2, UserX } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

export function InterviewActions({
  interviewId,
  candidateName,
  canCancel,
  canMarkNoShow,
}: {
  interviewId: string;
  candidateName: string;
  canCancel: boolean;
  canMarkNoShow: boolean;
}) {
  const t = useTranslations("interviews");
  const common = useTranslations("common");
  const toast = useToast();
  const router = useRouter();
  const [confirm, setConfirm] = useState<"cancel" | "no-show" | null>(null);
  const [busy, setBusy] = useState(false);
  if (!canCancel && !canMarkNoShow) return null;

  async function run(action: "cancel" | "no-show") {
    setBusy(true);
    try {
      await api(`/v1/interviews/${interviewId}/${action}`, { body: {} });
      toast.push({ tone: "success", title: action === "cancel" ? t("cancelled", { name: candidateName }) : t("markedNoShow", { name: candidateName }) });
      setConfirm(null);
      router.refresh();
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {canMarkNoShow ? (
        <Button size="sm" variant="ghost" onClick={() => setConfirm("no-show")} icon={<UserX className="size-4" strokeWidth={1.75} aria-hidden />}>
          {t("noShow")}
        </Button>
      ) : null}
      {canCancel ? (
        <Button size="sm" variant="ghost" className="text-danger-700 dark:text-red-copper" onClick={() => setConfirm("cancel")} icon={<CalendarX2 className="size-4" strokeWidth={1.75} aria-hidden />}>
          {t("cancel")}
        </Button>
      ) : null}
      <Dialog
        open={confirm !== null}
        onClose={() => setConfirm(null)}
        title={confirm === "cancel" ? t("cancelTitle", { name: candidateName }) : t("noShowTitle", { name: candidateName })}
        description={confirm === "cancel" ? t("cancelBody") : t("noShowBody")}
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setConfirm(null)}><Undo2 aria-hidden />
              {common("back")}
            </Button>
            <Button variant={confirm === "cancel" ? "danger" : "primary"} loading={busy} onClick={() => confirm && run(confirm)}>
              {confirm === "cancel" ? t("cancelConfirm") : t("noShowConfirm")}
            </Button>
          </>
        }
      />
    </>
  );
}
