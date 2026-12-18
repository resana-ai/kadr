import { CircleAlert } from "lucide-react";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";
import { LocaleSwitch } from "@/components/locale-switch";
import { OrgMark } from "@/components/org-mark";
import { PortalNav } from "@/components/portal-nav";
import { Link } from "@/i18n/navigation";
import { loadPortal } from "@/lib/portal";
import type { Locale } from "@/lib/types";

type Params = Promise<{ locale: string; token: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "portal" });
  return { title: t("title"), robots: { index: false, follow: false }, referrer: "no-referrer" };
}

export default async function PortalLayout({ children, params }: { children: ReactNode; params: Params }) {
  const { locale: raw, token } = await params;
  const locale = raw as Locale;
  setRequestLocale(locale);
  const [loaded, t] = await Promise.all([loadPortal(token), getTranslations({ locale })]);
  if (!loaded.ok) {
    return (
      <main id="main" className="mx-auto flex min-h-dvh max-w-md flex-col items-center justify-center gap-4 px-4 text-center">
        <CircleAlert className="size-12 text-muted" aria-hidden />
        <h1 className="text-2xl font-bold">{loaded.reason === "expired" ? t("portal.expired") : t("portal.notFound")}</h1>
        <p className="text-muted">{t("portal.expiredBody")}</p>
        <Link href="/p" className="btn-brand h-11 px-5">
          {t("resend.title")}
        </Link>
      </main>
    );
  }
  const status = loaded.status;
  const items = [
    { href: `/p/${token}`, label: t("portal.title") },
    ...(status.interviews.some((i) => i.status === "proposed") ? [{ href: `/p/${token}/schedule`, label: t("schedule.title") }] : []),
    ...(status.offer ? [{ href: `/p/${token}/offer`, label: t("offer.title") }] : []),
    { href: `/p/${token}/privacy`, label: t("portal.privacy") },
  ];
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b border-line bg-surface">
        <div className="mx-auto max-w-3xl px-4 sm:px-6">
          <div className="flex items-center gap-3 py-3">
            <OrgMark name={status.org.name} logo={status.org.logo_url} size={36} />
            <span className="min-w-0 flex-1 truncate font-bold">{status.org.name}</span>
            <LocaleSwitch />
          </div>
          <PortalNav items={items} />
        </div>
      </header>
      <main id="main" className="mx-auto w-full max-w-3xl flex-1 px-4 py-8 sm:px-6">
        {children}
      </main>
    </div>
  );
}
