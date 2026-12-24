"use client";

import { Button } from "@resana/ui/button";
import { useToast } from "@resana/ui/toast";
import { MailPlus } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { useRouter } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import { ApiError } from "@/lib/api/problem";

export function InboundAddressButton({ jobId }: { jobId: string }) {
  const t = useTranslations("job.overview");
  const common = useTranslations("common");
  const toast = useToast();
  const router = useRouter();
  const [busy, setBusy] = useState(false);

  async function create() {
    setBusy(true);
    try {
      const res = await api<{ address: string }>(`/v1/jobs/${jobId}/inbound-address`, { body: {} });
      toast.push({ tone: "success", title: t("inboundCreated"), description: res.address });
      router.refresh();
    } catch (error) {
      toast.push({ tone: "error", title: common("errorTitle"), description: error instanceof ApiError ? error.message : undefined });
    } finally {
      setBusy(false);
    }
  }

  return (
    <Button size="sm" variant="soft" loading={busy} onClick={create} icon={<MailPlus className="size-4" strokeWidth={1.75} aria-hidden />}>
      {t("inboundCreate")}
    </Button>
  );
}
