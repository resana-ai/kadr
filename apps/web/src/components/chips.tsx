import { Badge, type BadgeTone } from "@resana/ui/badge";
import { useTranslations } from "next-intl";
import type { Band } from "@/lib/types";

const JOB_TONE: Record<string, BadgeTone> = {
  draft: "neutral",
  pending_approval: "violet",
  open: "success",
  paused: "copper",
  closed: "neutral",
  filled: "sky",
  archived: "neutral",
};

export function JobStatusBadge({ status }: { status: string }) {
  const t = useTranslations("status.job");
  return (
    <Badge tone={JOB_TONE[status] ?? "neutral"}>
      {status === "open" ? <span className="size-1.5 rounded-full bg-current" aria-hidden /> : null}
      {t(status)}
    </Badge>
  );
}

const BAND_TONE: Record<string, BadgeTone> = { A: "success", B: "sky", C: "copper", insufficient: "neutral" };

export function BandBadge({ band, status }: { band: Band | null | undefined; status?: string }) {
  const t = useTranslations("status.band");
  if (!band) {
    if (status && status !== "done") return <Badge tone="neutral">{t(`pending.${status}`)}</Badge>;
    return null;
  }
  return (
    <Badge tone={BAND_TONE[band] ?? "neutral"} className="font-latin font-bold">
      {band === "insufficient" ? t("insufficient") : band}
    </Badge>
  );
}

const PUB_TONE: Record<string, BadgeTone> = {
  queued: "neutral",
  scheduled: "violet",
  publishing: "sky",
  published: "success",
  pending_review: "violet",
  awaiting_manual: "copper",
  failed: "danger",
  expired: "neutral",
  removed: "neutral",
};

export function PublicationBadge({ status }: { status: string }) {
  const t = useTranslations("status.publication");
  return <Badge tone={PUB_TONE[status] ?? "neutral"}>{t(status)}</Badge>;
}

export function ApplicationStatusBadge({ status }: { status: string }) {
  const t = useTranslations("status.application");
  const tone: BadgeTone =
    status === "hired" ? "success" : status === "rejected" ? "danger" : status === "withdrawn" ? "neutral" : status === "rejection_scheduled" ? "copper" : "sky";
  return <Badge tone={tone}>{t(status)}</Badge>;
}
