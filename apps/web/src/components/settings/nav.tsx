"use client";

import { cn } from "@resana/ui/cn";
import { useQuery } from "@tanstack/react-query";
import { Bell, Building2, CalendarHeart, CreditCard, GitBranch, ListPlus, ListX, type LucideIcon, Mail, Puzzle, Rss, Shield, SlidersHorizontal, Users, Webhook, Workflow } from "lucide-react";
import { useTranslations } from "next-intl";
import { SettingsMenu } from "@/components/settings-menu";
import { Link, usePathname } from "@/i18n/navigation";
import { api } from "@/lib/api/browser";
import type { Channel } from "@/lib/types";
import { SECTION_KEYS, type SectionKey } from "./sections";

const ICONS: Record<SectionKey, LucideIcon> = {
  general: SlidersHorizontal,
  preferences: Bell,
  members: Users,
  pipelines: GitBranch,
  automation: Workflow,
  fields: ListPlus,
  templates: Mail,
  reasons: ListX,
  holidays: CalendarHeart,
  structure: Building2,
  privacy: Shield,
  feeds: Rss,
  companion: Puzzle,
  webhooks: Webhook,
  plan: CreditCard,
};

export function SettingsNav() {
  const t = useTranslations("settings");
  const pathname = usePathname();
  const channels = useQuery({ queryKey: ["channels"], queryFn: () => api<{ items: Channel[] }>("/v1/channels") });
  const served = channels.data?.items.some((c) => c.companion_served === true);
  const keys = SECTION_KEYS.filter((key) => key !== "companion" || served);
  const current = keys.find((key) => pathname === `/settings/${key}`);
  const CurrentIcon = current ? ICONS[current] : null;
  return (
    <SettingsMenu
      label={t("title")}
      current={current ? t(`sections.${current}`) : t("title")}
      icon={CurrentIcon ? <CurrentIcon className="size-4" aria-hidden /> : null}
    >
      {keys.map((key) => {
        const Icon = ICONS[key];
        const href = `/settings/${key}`;
        const active = pathname === href;
        return (
          <Link
            key={key}
            href={href}
            aria-current={active ? "page" : undefined}
            className={cn(
              "flex min-h-11 shrink-0 items-center gap-2.5 rounded-xl px-3 py-2 text-sm transition-colors",
              active ? "bg-accent/10 font-bold text-accent" : "text-muted hover:bg-fg/5 hover:text-fg",
            )}
          >
            <Icon className="size-4" strokeWidth={1.75} aria-hidden />
            {t(`sections.${key}`)}
          </Link>
        );
      })}
    </SettingsMenu>
  );
}
