"use client";

import { useToast } from "@resana/ui/toast";
import { useTranslations } from "next-intl";
import { useState } from "react";
import { ApiError } from "@/lib/api/problem";

export function useSave() {
  const t = useTranslations("settings");
  const toast = useToast();
  const [busy, setBusy] = useState(false);

  async function run<T>(action: () => Promise<T>, success: string = t("saved")): Promise<T | null> {
    setBusy(true);
    try {
      const value = await action();
      toast.push({ tone: "success", title: success });
      return value;
    } catch (error) {
      toast.push({ tone: "error", title: t("failed"), description: error instanceof ApiError ? error.message : undefined });
      return null;
    } finally {
      setBusy(false);
    }
  }

  return { busy, run };
}
