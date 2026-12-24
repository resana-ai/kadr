"use client";

import { Button } from "@resana/ui/button";
import { useToast } from "@resana/ui/toast";
import { Download } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

export function ExportButton({ candidateId }: { candidateId: string }) {
  const t = useTranslations("candidates");
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  async function run() {
    setBusy(true);
    try {
      const data = await api<unknown>(`/v1/candidates/${candidateId}/data-export`, { method: "POST" });
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      const link = document.createElement("a");
      link.href = url;
      link.download = `candidate-${candidateId}.json`;
      link.click();
      URL.revokeObjectURL(url);
    } catch (error) {
      toast.push({ tone: "error", title: t("exportFailed"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Button variant="outline" onClick={run} loading={busy} icon={<Download className="size-4" strokeWidth={1.75} aria-hidden />}>
      {t("export")}
    </Button>
  );
}
