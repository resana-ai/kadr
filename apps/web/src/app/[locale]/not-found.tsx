import { EmptyState } from "@resana/ui/feedback";
import { buttonClass } from "@resana/ui/button";
import { useTranslations } from "next-intl";
import { Link } from "@/i18n/navigation";

export default function NotFound() {
  const t = useTranslations("errors");
  return (
    <main id="main" className="grid min-h-[70dvh] place-items-center px-4">
      <EmptyState heading="h1" art="search"
        title={t("notFoundTitle")}
        description={t("notFoundBody")}
        action={
          <Link href="/" className={buttonClass({ variant: "solid" })}>
            {t("backHome")}
          </Link>
        }
      />
    </main>
  );
}
