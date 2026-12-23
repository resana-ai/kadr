import { ProductIcon } from "@resana/ui/product-icon";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import GuideArt from "@/components/guide-art";
import { HiringScene } from "@/components/hiring-scene";
import { ThemeToggle } from "@/components/shell/theme-toggle";
import { SignInButton, SignInLocale } from "./signin-button";
import { SignInNotice } from "./signin-notice";

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "signin" });
  return { title: t("title") };
}

export default async function SignInPage({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("signin");
  return (
    <main id="main">
      <Suspense>
        <SignInNotice text={t("failed")} />
      </Suspense>
      <HiringScene
        resources={<GuideArt locale={locale === "fa" ? "fa" : "en"} />}
        locale={locale}
        market={process.env.RESANA_DISCOVERY_URL}
        companionUrls={[process.env.NIROO_PUBLIC_URL, process.env.FORI_WEB_URL]}
        brand={
          <>
            <ProductIcon size={48} label={t("productName")} />
            {t("productName")}
          </>
        }
        controls={
          <>
            <Suspense>
              <SignInLocale locale={locale} />
            </Suspense>
            <ThemeToggle />
          </>
        }
        cta={
          <Suspense fallback={<div className="h-12 rounded-control bg-fg/5" />}>
            <SignInButton label={t("cta")} locale={locale} />
          </Suspense>
        }
      />
    </main>
  );
}
