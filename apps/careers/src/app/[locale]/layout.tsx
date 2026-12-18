import type { Metadata, Viewport } from "next";
import localFont from "next/font/local";
import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getMessages, getTranslations, setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";
import { ThemeScript } from "@/components/theme-script";
import { routing } from "@/i18n/routing";
import { env } from "@/lib/env";
import "@/styles/globals.css";

const vazirmatn = localFont({
  src: "../../fonts/Vazirmatn-Arabic.woff2",
  variable: "--font-vazirmatn",
  weight: "100 900",
  display: "swap",
});

const sora = localFont({
  src: "../../fonts/Sora-Latin.woff2",
  variable: "--font-sora",
  weight: "100 800",
  display: "swap",
});

const CLIENT_NAMESPACES = ["common", "apply", "errors", "portal", "labels"] as const;

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "meta" });
  return {
    metadataBase: new URL(env.publicUrl),
    title: { default: t("title"), template: "%s" },
    description: t("description"),
    icons: { icon: "/icon.svg", apple: "/apple-touch-icon.png" },
  };
}

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F6F6F6" },
    { media: "(prefers-color-scheme: dark)", color: "#090909" },
  ],
  width: "device-width",
  initialScale: 1,
};

export default async function LocaleLayout({ children, params }: { children: ReactNode; params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const nonce = (await headers()).get("x-nonce") ?? undefined;
  const t = await getTranslations({ locale, namespace: "common" });
  const messages = await getMessages({ locale });
  const clientMessages = Object.fromEntries(CLIENT_NAMESPACES.map((ns) => [ns, messages[ns]]));
  return (
    <html data-theme="dark" lang={locale} dir={locale === "fa" ? "rtl" : "ltr"} className={`${vazirmatn.variable} ${sora.variable}`} suppressHydrationWarning>
      <head>
        <ThemeScript nonce={nonce} />
      </head>
      <body className="min-h-dvh bg-bg font-sans text-fg antialiased">
        <a href="#main" className="sr-only z-[100] rounded-xl bg-surface px-4 py-2 focus:not-sr-only focus:fixed focus:start-4 focus:top-4">
          {t("skipToContent")}
        </a>
        <NextIntlClientProvider locale={locale} messages={clientMessages} timeZone="Asia/Tehran">
          {children}
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
