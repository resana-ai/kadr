"use client";

import { Button } from "@resana/ui/button";
import { Check, ChevronDown, Copy, History, Link2 } from "lucide-react";
import { useTranslations } from "next-intl";
import { useId, useRef, useState } from "react";
import type { Application } from "@/lib/types";

type Subject = Pick<Application, "id" | "status" | "capabilities"> & {
  candidate: Pick<Application["candidate"], "anonymized" | "contact_hidden">;
};

function eligible(data: Subject, id: string) {
  return (
    data.id === id &&
    /^app_[0-9A-HJKMNP-TV-Z]{26}$/.test(id) &&
    data.status === "active" &&
    data.capabilities.manage === true &&
    data.capabilities.view_contact === true &&
    data.candidate.anonymized === false &&
    data.candidate.contact_hidden === false
  );
}

export function SharedInvitation({
  application,
  applicationId,
  onVerify,
  onTimeline,
}: {
  application: Subject;
  applicationId: string;
  onVerify: () => Promise<Subject | undefined>;
  onTimeline: () => void;
}) {
  const t = useTranslations("application.sharedInvitation");
  const id = useId();
  const panel = useRef<HTMLDetailsElement>(null);
  const [feedback, setFeedback] = useState<"manual" | "copied" | "unavailable" | null>(null);
  const [checking, setChecking] = useState(false);
  if (!eligible(application, applicationId)) return null;

  const reference = `kadr:${applicationId}`;
  async function copy() {
    setChecking(true);
    setFeedback(null);
    try {
      const current = panel.current;
      const fresh = await onVerify();
      if (!current?.open || panel.current !== current) return;
      if (!fresh || !eligible(fresh, applicationId)) {
        setFeedback("unavailable");
        return;
      }
      try {
        await navigator.clipboard.writeText(reference);
        setFeedback("copied");
      } catch {
        setFeedback("manual");
      }
    } catch {
      setFeedback("unavailable");
    } finally {
      setChecking(false);
    }
  }

  return (
    <details ref={panel} className="group rounded-xl border border-line px-3 py-2 text-sm"
      onToggle={(event) => { if (!event.currentTarget.open) setFeedback(null); }}>
      <summary className="flex cursor-pointer list-none items-center gap-2 rounded-md font-medium focus-visible:outline-2">
        <Link2 className="size-4 shrink-0 text-muted" aria-hidden />
        {t("title")}
        <ChevronDown className="ms-auto size-4 shrink-0 text-muted group-open:rotate-180" aria-hidden />
      </summary>
      <div className="mt-3 flex min-w-0 flex-col gap-2">
        <p className="text-xs leading-6 text-muted" id={id}>{t("hint")}</p>
        <div className="flex flex-wrap items-center gap-2">
          <Button size="sm" variant="outline" type="button" onClick={copy} loading={checking} aria-describedby={id}
            icon={feedback === "copied" ? <Check className="size-4" aria-hidden /> : <Copy className="size-4" aria-hidden />}>
            {t("copy")}
          </Button>
          <Button size="sm" variant="ghost" type="button" onClick={onTimeline}
            icon={<History className="size-4" aria-hidden />}>
            {t("timeline")}
          </Button>
        </div>
        <span role="status" className="text-xs empty:hidden">{feedback && t(feedback)}</span>
        {feedback === "manual" ? (
          <input
            ref={(field) => { field?.focus(); field?.select(); }}
            readOnly
            value={reference}
            aria-label={t("reference")}
            aria-describedby={id}
            dir="ltr"
            className="min-w-0 rounded-lg border border-line bg-surface px-2 py-2 font-mono text-xs"
          />
        ) : null}
        <ul className="list-disc space-y-1 ps-5 text-xs leading-5">
          <li>{t("vaght")}</li>
          <li>{t("sohbat")}</li>
          <li>{t("tavan")}</li>
        </ul>
      </div>
    </details>
  );
}
