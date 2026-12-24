import { cn } from "@resana/ui/cn";
import { getTranslations } from "next-intl/server";
import { Link } from "@/i18n/navigation";

const TABS = ["messages", "jobs", "offers"] as const;

export async function TemplateTabs({ current }: { current: (typeof TABS)[number] }) {
  const t = await getTranslations("settings.templateTabs");
  return (
    <nav aria-label={t("label")} className="inline-flex w-fit gap-1 rounded-control border border-line bg-surface p-1">
      {TABS.map((tab) => (
        <Link
          key={tab}
          href={tab === "messages" ? "/settings/templates" : `/settings/templates?kind=${tab}`}
          aria-current={tab === current ? "page" : undefined}
          className={cn("rounded-[0.4375rem] px-4 py-1.5 text-sm font-medium transition-colors", tab === current ? "bg-ink-950 text-white dark:bg-ink-100 dark:text-ink-950" : "text-muted hover:text-fg")}
        >
          {t(tab)}
        </Link>
      ))}
    </nav>
  );
}
