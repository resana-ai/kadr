"use client";

import { Button } from "@resana/ui/button";
import { useToast } from "@resana/ui/toast";
import { GitMerge, X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

export function DuplicateActions({ suggestionId, a, b }: { suggestionId: string; a: string; b: string }) {
  const t = useTranslations("duplicates");
  const toast = useToast();
  const router = useRouter();
  const [busy, setBusy] = useState<string | null>(null);

  async function run(key: string, path: string, body: unknown, done: string) {
    setBusy(key);
    try {
      await api(path, { method: "POST", body });
      toast.push({ tone: "success", title: done });
      router.refresh();
    } catch (error) {
      toast.push({ tone: "error", title: t("failed"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="flex flex-wrap gap-2">
      <Button size="sm" variant="outline" loading={busy === "left"} disabled={busy !== null} onClick={() => run("left", `/v1/candidates/${a}/merge`, { other_candidate_id: b }, t("merged"))} icon={<GitMerge className="size-4" strokeWidth={1.75} aria-hidden />}>
        {t("keepLeft")}
      </Button>
      <Button size="sm" variant="outline" loading={busy === "right"} disabled={busy !== null} onClick={() => run("right", `/v1/candidates/${b}/merge`, { other_candidate_id: a }, t("merged"))} icon={<GitMerge className="size-4" strokeWidth={1.75} aria-hidden />}>
        {t("keepRight")}
      </Button>
      <Button size="sm" variant="ghost" loading={busy === "dismiss"} disabled={busy !== null} onClick={() => run("dismiss", `/v1/duplicates/${suggestionId}/dismiss`, {}, t("dismissed"))} icon={<X className="size-4" aria-hidden />}>
        {t("dismiss")}
      </Button>
    </div>
  );
}
