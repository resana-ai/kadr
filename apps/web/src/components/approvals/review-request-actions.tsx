"use client";

import { Button } from "@resana/ui/button";
import { cn } from "@resana/ui/cn";
import { Dialog } from "@resana/ui/dialog";
import { Field } from "@resana/ui/field";
import { Select, Textarea } from "@resana/ui/input";
import { useToast } from "@resana/ui/toast";
import { useQuery } from "@tanstack/react-query";
import { Gavel, UserPlus, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";
import type { Member } from "@/lib/types";

export function ReviewRequestActions({
  requestId,
  reviewerId,
  previousDeciderId,
  canAssign,
  canResolve,
}: {
  requestId: string;
  reviewerId: string | null;
  previousDeciderId: string | null;
  canAssign: boolean;
  canResolve: boolean;
}) {
  const t = useTranslations("reviewRequests");
  const common = useTranslations("common");
  const toast = useToast();
  const router = useRouter();
  const [dialog, setDialog] = useState<"assign" | "resolve" | null>(null);
  const [reviewer, setReviewer] = useState(reviewerId ?? "");
  const [outcome, setOutcome] = useState<"upheld" | "reopened">("upheld");
  const [resolution, setResolution] = useState("");
  const [busy, setBusy] = useState(false);
  const members = useQuery({ queryKey: ["members"], queryFn: () => api<{ items: Member[] }>("/v1/members"), enabled: dialog === "assign" });
  const eligible = (members.data?.items ?? []).filter((m) => m.active !== false && ["owner", "admin", "recruiter", "hiring_manager"].includes(m.role));

  async function run(path: string, body: unknown, done: string) {
    setBusy(true);
    try {
      await api(`/v1/review-requests/${requestId}/${path}`, { body });
      toast.push({ tone: "success", title: done });
      setDialog(null);
      router.refresh();
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-wrap gap-2">
      {canAssign ? (
        <Button size="sm" variant="outline" onClick={() => setDialog("assign")} icon={<UserPlus className="size-4" strokeWidth={1.75} aria-hidden />}>
          {reviewerId ? t("reassign") : t("assign")}
        </Button>
      ) : null}
      {canResolve ? (
        <Button size="sm" variant="primary" onClick={() => setDialog("resolve")} icon={<Gavel className="size-4" strokeWidth={1.75} aria-hidden />}>
          {t("resolve")}
        </Button>
      ) : null}
      <Dialog
        open={dialog === "assign"}
        onClose={() => setDialog(null)}
        title={t("assignTitle")}
        description={t("assignHint")}
        size="sm"
        footer={
          <>
            <Button variant="ghost" onClick={() => setDialog(null)}><X aria-hidden />
              {common("cancel")}
            </Button>
            <Button variant="primary" loading={busy} disabled={!reviewer} onClick={() => run("assign", { reviewer_id: reviewer }, t("assigned"))}>
              {t("assign")}
            </Button>
          </>
        }
      >
        <Field label={t("reviewer")}>
          {(p) => (
            <Select {...p} value={reviewer} onChange={(e) => setReviewer(e.target.value)}>
              <option value="">{members.isLoading ? common("loading") : t("chooseReviewer")}</option>
              {eligible.map((m) => (
                <option key={m.user_id} value={m.user_id} disabled={m.user_id === previousDeciderId}>
                  {m.name}
                  {m.user_id === previousDeciderId ? ` · ${t("decidedBefore")}` : ""}
                </option>
              ))}
            </Select>
          )}
        </Field>
      </Dialog>
      <Dialog
        open={dialog === "resolve"}
        onClose={() => setDialog(null)}
        title={t("resolveTitle")}
        description={t("resolveHint")}
        footer={
          <>
            <Button variant="ghost" onClick={() => setDialog(null)}><X aria-hidden />
              {common("cancel")}
            </Button>
            <Button variant="primary" loading={busy} disabled={resolution.trim().length < 10} onClick={() => run("resolve", { outcome, resolution: resolution.trim() }, t("resolved"))}>
              {t("send")}
            </Button>
          </>
        }
      >
        <div className="flex flex-col gap-4">
          <fieldset>
            <legend className="mb-2 text-sm font-medium">{t("outcome")}</legend>
            <div className="grid gap-2 sm:grid-cols-2">
              {(["upheld", "reopened"] as const).map((value) => (
                <label
                  key={value}
                  className={cn(
                    "flex cursor-pointer flex-col gap-1 rounded-xl border p-3 text-sm transition-colors",
                    outcome === value ? "border-accent bg-accent/5" : "border-line hover:border-fg/20",
                  )}
                >
                  <span className="flex items-center gap-2 font-semibold">
                    <input type="radio" name={`outcome-${requestId}`} checked={outcome === value} onChange={() => setOutcome(value)} className="accent-sky-700" />
                    {t(`outcomes.${value}`)}
                  </span>
                  <span className="text-xs text-muted">{t(`outcomeHints.${value}`)}</span>
                </label>
              ))}
            </div>
          </fieldset>
          <Field label={t("resolution")} hint={t("resolutionHint")} required>
            {(p) => <Textarea {...p} rows={4} value={resolution} onChange={(e) => setResolution(e.target.value)} />}
          </Field>
        </div>
      </Dialog>
    </div>
  );
}
