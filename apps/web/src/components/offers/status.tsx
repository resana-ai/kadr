import { Badge, type BadgeTone } from "@resana/ui/badge";
import { useTranslations } from "next-intl";

const TONE: Record<string, BadgeTone> = {
  draft: "neutral",
  pending_approval: "violet",
  approved: "sky",
  sent: "copper",
  accepted: "success",
  declined: "danger",
  expired: "neutral",
  withdrawn: "neutral",
};

export function OfferStatusBadge({ status }: { status: string }) {
  const t = useTranslations("offers.status");
  return <Badge tone={TONE[status] ?? "neutral"}>{t.has(status) ? t(status) : status}</Badge>;
}
