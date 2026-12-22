"use client";

import { buttonClass, Button } from "@resana/ui/button";
import { EmptyState } from "@resana/ui/feedback";
import { House, RotateCcw } from "lucide-react";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";

export default function ErrorPage({
  error,
  retry,
}: {
  error: Error & { digest?: string };
  retry: () => void;
}) {
  const t = useTranslations("errors");
  return (
    <main id="main" className="grid min-h-[70dvh] place-items-center px-4">
      <div role="alert">
        <EmptyState
          heading="h1"
          device="tools"
          title={t("genericTitle")}
          description={
            <>
              {t("genericBody")}
              {error.digest ? <bdi className="mt-1 block text-xs">{error.digest}</bdi> : null}
            </>
          }
          action={
            <>
              <Button variant="solid" onClick={retry}>
                <RotateCcw aria-hidden /> {t("retry")}
              </Button>
              <Link href="/" className={buttonClass({ variant: "outline" })}>
                <House aria-hidden /> {t("backHome")}
              </Link>
            </>
          }
        />
      </div>
    </main>
  );
}
