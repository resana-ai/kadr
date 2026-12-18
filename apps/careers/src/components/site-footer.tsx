import { getTranslations } from "next-intl/server";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/lib/types";

export async function SiteFooter({ locale }: { locale: Locale }) {
  const t = await getTranslations({ locale, namespace: "common" });
  return (
    <footer className="mt-16 border-t border-line">
      <div className="mx-auto flex max-w-5xl flex-wrap items-center justify-between gap-3 px-4 py-6 text-sm text-muted sm:px-6">
        <Link href="/p" className="hover:text-fg">
          {t("trackApplication")}
        </Link>
        <a href="https://kadr.resana.ai" className="inline-flex items-center gap-2 hover:text-fg" rel="noopener">
          <img src={locale === "fa" ? "/kadr-logo-fa.svg" : "/kadr-logo.svg"} alt="" width={56} height={20} className="h-5 w-auto dark:hidden" />
          <img src={locale === "fa" ? "/kadr-logo-fa-on-dark.svg" : "/kadr-logo-on-dark.svg"} alt="" width={56} height={20} className="hidden h-5 w-auto dark:block" />
          {t("poweredBy")}
        </a>
      </div>
    </footer>
  );
}
