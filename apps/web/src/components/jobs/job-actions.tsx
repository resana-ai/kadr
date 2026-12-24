"use client";

import { Button } from "@resana/ui/button";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Select } from "@resana/ui/input";
import { Menu } from "@resana/ui/menu";
import { useToast } from "@resana/ui/toast";
import { Archive, Copy, MoreHorizontal, Pause, Play, RotateCcw, X, XCircle } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

export function JobActions({ jobId, status, canManage }: { jobId: string; status: string; canManage: boolean }) {
  const t = useTranslations("job.actions");
  const common = useTranslations("common");
  const router = useRouter();
  const toast = useToast();
  const [closing, setClosing] = useState(false);
  const [reason, setReason] = useState("cancelled");
  const [notify, setNotify] = useState(false);
  const [busy, setBusy] = useState(false);

  async function run(path: string, body: unknown = {}, done?: string) {
    setBusy(true);
    try {
      const res = await api<{ id?: string; job?: { id: string } }>(`/v1/jobs/${jobId}/${path}`, { body });
      toast.push({ tone: "success", title: done ?? common("saved") });
      if (path === "duplicate" && res.id) router.push(`/jobs/${res.id}/edit`);
      else router.refresh();
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  if (!canManage) return null;
  const items = [
    ...(status === "open" ? [{ id: "pause", label: t("pause"), icon: <Pause className="size-4" aria-hidden />, onSelect: () => run("pause", {}, t("paused")) }] : []),
    ...(status === "paused" ? [{ id: "resume", label: t("resume"), icon: <Play className="size-4" aria-hidden />, onSelect: () => run("resume", {}, t("resumed")) }] : []),
    ...(["closed", "filled"].includes(status) ? [{ id: "reopen", label: t("reopen"), icon: <RotateCcw className="size-4" aria-hidden />, onSelect: () => run("reopen", {}, t("reopened")) }] : []),
    { id: "duplicate", label: t("duplicate"), icon: <Copy className="size-4" aria-hidden />, onSelect: () => run("duplicate", {}, t("duplicated")) },
    ...(["closed", "filled", "draft"].includes(status) ? [{ id: "archive", label: t("archive"), icon: <Archive className="size-4" aria-hidden />, onSelect: () => run("archive", {}, t("archived")) }] : []),
    ...(["open", "paused", "filled"].includes(status) ? [{ id: "close", label: t("close"), danger: true, icon: <XCircle className="size-4" aria-hidden />, onSelect: () => setClosing(true) }] : []),
  ];

  return (
    <>
      <Menu
        label={t("menu")}
        items={items}
        trigger={(props) => (
          <Button {...props} variant="outline" size="icon" aria-label={t("menu")} loading={busy}>
            {busy ? null : <MoreHorizontal className="size-5" strokeWidth={1.75} aria-hidden />}
          </Button>
        )}
      />
      <Dialog
        open={closing}
        onClose={() => setClosing(false)}
        title={t("closeTitle")}
        description={t("closeBody")}
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setClosing(false)}><X aria-hidden />
              {common("cancel")}
            </Button>
            <Button
              variant="danger"
              loading={busy}
              onClick={async () => {
                await run("close", { reason, notify_open_applications: notify }, t("closed"));
                setClosing(false);
              }}
            >
              {t("close")}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-4">
          <Field label={t("reason")}>
            {(p) => (
              <Select {...p} value={reason} onChange={(e) => setReason(e.target.value)}>
                {["filled", "cancelled", "expired"].map((r) => (
                  <option key={r} value={r}>
                    {t(`reasons.${r}`)}
                  </option>
                ))}
              </Select>
            )}
          </Field>
          <label className="flex items-start gap-2.5 text-sm">
            <input type="checkbox" className="mt-1 size-4 accent-sky-700" checked={notify} onChange={(e) => setNotify(e.target.checked)} />
            <span>
              <span className="block font-medium">{t("notify")}</span>
              <span className="block text-xs text-muted">{t("notifyHint")}</span>
            </span>
          </label>
        </div>
      </Dialog>
    </>
  );
}
