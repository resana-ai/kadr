import type { CSSProperties, ReactNode } from "react";
import { setRequestLocale } from "next-intl/server";
import { SiteFooter } from "@/components/site-footer";
import { SiteHeader } from "@/components/site-header";
import { accentInk, safeAccent } from "@/lib/localize";
import { loadSite } from "@/lib/site";
import type { Locale } from "@/lib/types";

export default async function CompanyLayout({ children, params }: { children: ReactNode; params: Promise<{ locale: string; company: string }> }) {
  const { locale: raw, company } = await params;
  const locale = raw as Locale;
  setRequestLocale(locale);
  const site = await loadSite(company);
  const accent = safeAccent(site.config.theme?.accent);
  const style = accent ? ({ "--brand": accent, "--brand-ink": accentInk(accent) } as CSSProperties) : undefined;
  return (
    <div style={style} className="flex min-h-dvh flex-col">
      <SiteHeader site={site} locale={locale} />
      <main id="main" className="flex-1">
        {children}
      </main>
      <SiteFooter locale={locale} />
    </div>
  );
}
