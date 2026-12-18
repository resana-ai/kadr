"use client";

import { useTranslations } from "next-intl";

export default function ErrorPage({ retry }: { error: Error & { digest?: string }; retry: () => void }) {
  const t = useTranslations("errors");
  return (
    <main id="main" className="mx-auto flex min-h-[70dvh] max-w-md flex-col items-center justify-center gap-3 px-4 text-center">
      <h1 className="text-2xl font-bold">{t("title")}</h1>
      <p className="text-muted">{t("generic")}</p>
      <button type="button" onClick={retry} className="btn-brand mt-4 h-11 px-5">
        {t("retry")}
      </button>
    </main>
  );
}
