import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { LocaleSwitch } from "@/components/locale-switch";
import { Notice } from "@/components/notice";
import { SubmitButton } from "@/components/submit-button";
import { Link } from "@/i18n/navigation";
import type { Locale } from "@/lib/types";
import { resendLinks } from "./[token]/actions";

type Params = Promise<{ locale: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "resend" });
  return { title: t("title"), robots: { index: false } };
}

export default async function ResendPage({ params, searchParams }: { params: Params; searchParams: Search }) {
  const { locale: raw } = await params;
  const locale = raw as Locale;
  setRequestLocale(locale);
  const [t, query] = await Promise.all([getTranslations({ locale }), searchParams]);
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="mx-auto flex w-full max-w-md items-center justify-between px-4 py-5">
        <Link href="/" className="text-sm text-muted hover:text-fg">{t("meta.title")}</Link>
        <LocaleSwitch />
      </header>
      <main id="main" className="mx-auto w-full max-w-md flex-1 px-4 py-10">
        <h1 className="text-2xl font-bold tracking-tight">{t("resend.title")}</h1>
        <p className="mt-2 text-muted">{t("resend.lead")}</p>
        {query.sent ? (
          <div className="mt-6">
            <Notice tone="success">{t("resend.sent")}</Notice>
          </div>
        ) : null}
        <form action={resendLinks.bind(null, locale)} className="mt-6 grid gap-3">
          <label className="grid gap-1 text-sm">
            <span>{t("resend.contact")}</span>
            <input name="contact" required minLength={5} maxLength={320} dir="ltr" autoComplete="email" className="h-11 rounded-control border border-line bg-surface px-3" />
          </label>
          <SubmitButton>{t("resend.submit")}</SubmitButton>
        </form>
      </main>
    </div>
  );
}
