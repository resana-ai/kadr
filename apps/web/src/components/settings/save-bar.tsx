"use client";

import { Button } from "@resana/ui/button";
import { Save } from "lucide-react";
import { useTranslations } from "next-intl";

export function SaveBar({ busy, disabled, onSave }: { busy: boolean; disabled?: boolean; onSave: () => void }) {
  const t = useTranslations("settings");
  return (
    <div className="flex justify-end border-t border-line pt-4">
      <Button variant="primary" onClick={onSave} loading={busy} disabled={disabled} icon={<Save className="size-4" strokeWidth={1.75} aria-hidden />}>
        {t("save")}
      </Button>
    </div>
  );
}
