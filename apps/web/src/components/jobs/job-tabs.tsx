"use client";

import { Button } from "@resana/ui/button";
import { Menu } from "@resana/ui/menu";
import { ListFilter } from "lucide-react";
import { cn } from "@resana/ui/cn";
import { formatNumber } from "@resana/ui/jalali";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef } from "react";
import { Link, usePathname, useRouter } from "@/i18n/navigation";

const TABS = ["", "/pipeline", "/review", "/compare", "/earlier", "/publish", "/form", "/kits", "/automation", "/team", "/activity", "/edit"] as const;

export function JobTabs({ jobId, counts }: { jobId: string; counts: { review: number } }) {
  const t = useTranslations("job.tabs");
  const locale = useLocale() as "fa" | "en";
  const pathname = usePathname();
  const router = useRouter();
  const base = `/jobs/${jobId}`;
  const nav = useRef<HTMLElement>(null);
  useEffect(() => {
    nav.current?.querySelector('[aria-current="page"]')?.scrollIntoView({ block: "nearest", inline: "center" });
  }, [pathname]);
  return (
    <div className="-mb-px flex items-center gap-1">
      <nav ref={nav} aria-label={t("label")} className="flex min-w-0 flex-1 gap-1 overflow-x-auto">
        {TABS.map((suffix) => {
          const href = `${base}${suffix}`;
          const active = suffix === "" ? pathname === base : pathname.startsWith(href);
          const key = suffix === "" ? "overview" : suffix.slice(1);
          return (
            <Link
              key={key}
              href={href}
              aria-current={active ? "page" : undefined}
              className={cn(
                "relative inline-flex h-11 items-center gap-2 whitespace-nowrap px-3 text-sm font-medium transition-colors",
                active ? "text-fg" : "text-muted hover:text-fg",
              )}
            >
              {t(key)}
              {key === "review" && counts.review > 0 ? (
                <span className="rounded-full bg-accent/15 px-1.5 text-xs font-bold tabular-nums text-accent">
                  {formatNumber(counts.review, locale)}
                </span>
              ) : null}
              <span aria-hidden className={cn("absolute inset-x-2 bottom-0 h-0.5 rounded-full", active ? "bg-flow" : "")} />
            </Link>
          );
        })}
      </nav>
      <Menu
        label={t("label")}
        items={TABS.map((suffix) => ({
          id: suffix || "overview",
          label: t(suffix.slice(1) || "overview"),
          disabled: pathname === base + suffix,
          onSelect: () => router.push(base + suffix),
        }))}
        trigger={(props) => (
          <Button {...props} variant="ghost" size="icon" aria-label={t("label")} title={t("label")}>
            <ListFilter aria-hidden className="size-4" />
          </Button>
        )}
      />
    </div>
  );
}
