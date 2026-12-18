import { ArrowLeft, ArrowRight, Building2, Search } from "lucide-react";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { LocaleSwitch } from "@/components/locale-switch";
import { OrgMark } from "@/components/org-mark";
import { Link } from "@/i18n/navigation";
import { read } from "@/lib/api";
import { orgName } from "@/lib/localize";
import type { Locale } from "@/lib/types";

interface SiteRow {
  slug: string;
  custom_domain: string | null;
  updated_at: string;
  org: { name: string; name_en: string | null; logo_url: string | null; verified: boolean };
}

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "meta" });
  return { title: t("title"), alternates: { languages: { en: "/", fa: "/fa" } } };
}

export default async function Home({ params }: { params: Promise<{ locale: string }> }) {
  const { locale: raw } = await params;
  const locale = raw as Locale;
  setRequestLocale(locale);
  const t = await getTranslations({ locale });
  const sites = (await read<{ items: SiteRow[] }>("/sites", { tags: ["sites"] }).catch(() => ({ items: [] }))).items;
  const Arrow = locale === "fa" ? ArrowLeft : ArrowRight;
  return (
    <div className="relative min-h-dvh overflow-hidden">
      <div aria-hidden className="pointer-events-none absolute inset-x-0 top-0 h-1 bg-flow" />
      <header className="mx-auto flex max-w-5xl items-center justify-between px-4 py-5 sm:px-6">
        <img src={locale === "fa" ? "/kadr-logo-fa.svg" : "/kadr-logo.svg"} alt="Kadr" width={80} height={28} className="h-7 w-auto dark:hidden" />
        <img src={locale === "fa" ? "/kadr-logo-fa-on-dark.svg" : "/kadr-logo-on-dark.svg"} alt="Kadr" width={80} height={28} className="hidden h-7 w-auto dark:block" />
        <LocaleSwitch />
      </header>
      <main id="main" className="mx-auto max-w-5xl px-4 pb-20 sm:px-6">
        <section className="py-12 sm:py-20">
          <p className="text-sm font-medium text-muted">{t("home.eyebrow")}</p>
          <h1 className="mt-3 max-w-2xl text-4xl font-bold leading-tight tracking-tight sm:text-5xl">
            <span className="text-flow">{t("home.title")}</span>
          </h1>
          <p className="mt-5 max-w-2xl text-lg text-muted">{t("home.lead")}</p>
          <Link href="/p" className="mt-8 inline-flex items-center gap-2 rounded-control border border-line bg-surface px-4 py-2.5 text-sm font-medium hover:bg-surface-2">
            <Search className="size-4" aria-hidden />
            {t("home.lostLink")}
          </Link>
        </section>
        <section aria-labelledby="companies">
          <h2 id="companies" className="text-lg font-bold"><Building2 aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />
            {t("home.companies")}
          </h2>
          {sites.length ? (
            <ul className="mt-4 grid gap-3 sm:grid-cols-2">
              {sites.map((site) => (
                <li key={site.slug}>
                  <Link href={`/c/${site.slug}`} className="group flex items-center gap-3 rounded-xl border border-line bg-surface px-4 py-3 transition-colors hover:border-brand/40">
                    <OrgMark name={orgName(site.org, locale)} logo={site.org.logo_url} size={40} />
                    <span className="min-w-0 flex-1">
                      <span className="block truncate font-semibold">{orgName(site.org, locale)}</span>
                      {site.org.verified ? <span className="text-xs text-muted">{t("common.verified")}</span> : null}
                    </span>
                    <Arrow className="size-4 text-muted group-hover:text-brand" aria-hidden />
                  </Link>
                </li>
              ))}
            </ul>
          ) : (
            <p className="mt-4 text-muted">{t("home.noCompanies")}</p>
          )}
        </section>
      </main>
    </div>
  );
}
