import { ScanText } from "lucide-react";
import { useTranslations } from "next-intl";
import { needsReview } from "@/lib/contact-review";

interface ReviewProps {
  sources: Record<string, unknown>;
  anonymous: boolean;
  emailVisible: boolean;
  phoneVisible: boolean;
  onReview?: () => void;
}

export function ResumeReview({ sources, anonymous, emailVisible, phoneVisible, onReview }: ReviewProps) {
  const t = useTranslations("candidates.review");
  if (anonymous) return null;

  const labels = [
    needsReview(sources, "name") && t("name"),
    emailVisible && needsReview(sources, "email") && t("email"),
    phoneVisible && needsReview(sources, "phone") && t("phone"),
    needsReview(sources, "profile.experience") && t("experience"),
  ].filter((label): label is string => typeof label === "string");
  if (!labels.length) return null;

  return (
    <aside aria-label={t("title")} className="flex flex-wrap items-center gap-3 rounded-xl border border-line bg-surface-2 p-3 text-sm">
      <div className="min-w-0 flex-1 basis-52">
        <h4 className="flex items-center gap-2 font-semibold">
          <ScanText aria-hidden className="size-4 shrink-0" />
          {t("title")}
        </h4>
        <ul className="my-2 flex flex-wrap gap-1.5">
          {labels.map((label) => (
            <li key={label} className="rounded-control border border-line bg-surface px-2 py-1 text-xs">{label}</li>
          ))}
        </ul>
        <p className="text-muted">{t("hint")}</p>
      </div>
      {onReview ? (
        <button type="button" className="min-h-11 rounded-control border border-line bg-surface px-3 font-medium hover:bg-fg/5" onClick={onReview}>
          {t("open")}
        </button>
      ) : null}
    </aside>
  );
}
