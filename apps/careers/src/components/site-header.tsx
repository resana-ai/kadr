import { ClipboardCheck } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { Link } from "@/i18n/navigation";
import { orgName } from "@/lib/localize";
import type { Locale, Site } from "@/lib/types";
import { LocaleSwitch } from "./locale-switch";
import { OrgMark } from "./org-mark";
import { VerifiedBadge } from "./verified-badge";

export async function SiteHeader({ site, locale }: { site: Site; locale: Locale }) {
  const t = await getTranslations({ locale, namespace: "common" });
  const name = orgName(site.org, locale);
  return (
    <header className="border-b border-line bg-surface/80 backdrop-blur supports-[backdrop-filter]:bg-surface/70">
      <div className="mx-auto flex max-w-5xl items-center gap-3 px-4 py-3 sm:px-6">
        <Link href={`/c/${site.slug}`} className="flex min-h-11 min-w-0 items-center gap-2">
          <OrgMark name={name} logo={site.org.logo_url} size={36} />
          <span dir="auto" className="truncate font-bold">{name}</span>
        </Link>
        {site.org.verified ? <VerifiedBadge label={t("verified")} /> : null}
        <span className="flex-1" />
        <Link href="/p" className="inline-flex min-h-11 min-w-11 shrink-0 items-center justify-center gap-2 rounded-control text-sm text-muted hover:bg-surface-2 hover:text-fg sm:px-2">
          <ClipboardCheck className="size-5" aria-hidden />
          <span className="sr-only sm:not-sr-only">{t("trackApplication")}</span>
        </Link>
        <LocaleSwitch />
      </div>
    </header>
  );
}
