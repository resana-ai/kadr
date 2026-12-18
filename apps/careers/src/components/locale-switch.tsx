"use client";

import { useSearchParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { Link, usePathname } from "@/i18n/navigation";
import { careerFilters } from "@/lib/localize";

export function LocaleSwitch() {
  const t = useTranslations("common");
  const locale = useLocale();
  const pathname = usePathname();
  const query = careerFilters(pathname, useSearchParams());
  const other = locale === "fa" ? "en" : "fa";
  return (
    <Link
      href={{ pathname, query }}
      locale={other}
      hrefLang={other}
      aria-label={t("languageLabel")}
      lang={other}
      className="inline-flex min-h-11 shrink-0 items-center rounded-control border border-line px-3 text-sm text-muted transition-colors hover:text-fg"
      prefetch={false}
    >
      {t("language")}
    </Link>
  );
}
