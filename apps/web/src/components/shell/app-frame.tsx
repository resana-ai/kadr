"use client";

import { ReviewScope } from "@/components/panel-review";

import { CopilotDock } from "@resana/ui/ai";
import { buttonClass } from "@resana/ui/button";
import { WorkspaceAssistant, assistantWorkspace } from "@/components/workspace-assistant";
import { Kbd } from "@resana/ui/feedback";
import { Menu as MenuIcon, Plus, Search } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { type ReactNode, useCallback, useState } from "react";
import { CommandPalette } from "@/components/command-palette";
import { useMe } from "@/components/me-context";
import { Link, usePathname } from "@/i18n/navigation";
import { reviewLinks } from "@/lib/copilot-launcher";
import { suggestionsFor } from "@/lib/copilot";
import { CopilotStrip } from "./copilot-strip";
import { Notifications } from "./notifications";
import { Sidebar } from "./sidebar";
import { ThemeToggle } from "./theme-toggle";
import { UserMenu } from "./user-menu";

export function AppFrame({
  children,
  orgs,
  approvals,
  canCreateJob,
  copilotUrl = null,
  reviewBase = null,
}: {
  children: ReactNode;
  orgs: { id: string; name: string; role: string }[];
  approvals: number;
  canCreateJob: boolean;
  copilotUrl?: string | null;
  reviewBase?: string | null;
}) {
  const t = useTranslations("shell");
  const me = useMe();
  const copilotOwner = JSON.stringify([
    me.user.id, me.org.id, me.user.actor_type, me.role, Object.entries(me.capabilities).sort(),
  ]);
  const [open, setOpen] = useState(false);
  const [palette, setPalette] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const lang = useLocale() === "fa" ? "fa" : "en";
  const pathname = usePathname();
  const reviewUrl = reviewLinks(reviewBase ?? undefined, me.org.id, lang)[0]?.href ?? null;
  const prompts = suggestionsFor(pathname, lang);
  const workspace = assistantWorkspace(copilotUrl, me.org.id, lang);
  return (
    <div className="workspace app-frame flex min-h-dvh lg:h-dvh lg:overflow-hidden">
      <Sidebar
        open={open}
        onClose={close}
        approvals={approvals}
        copilotUrl={copilotUrl}
        reviewUrl={reviewUrl}
      />
      <div inert={open} className="flex min-w-0 flex-1 flex-col">
        <div className="app-sheet flex min-h-dvh flex-1 flex-col lg:min-h-0 lg:overflow-y-auto lg:rounded-2xl">
          <header className="workspace-top sticky top-0 z-20 flex h-14 shrink-0 items-center gap-1.5 border-b border-line bg-bg/85 px-2 backdrop-blur-md sm:px-6 lg:px-8">
            <button
              type="button"
              onClick={() => setOpen(true)}
              id="kadr-nav-trigger"
              aria-expanded={open}
              aria-controls="kadr-nav"
              className="grid size-11 shrink-0 place-items-center rounded-control text-muted hover:bg-fg/5 lg:hidden"
              aria-label={t("openMenu")}
            >
              <MenuIcon className="size-5" strokeWidth={1.75} aria-hidden />
            </button>
            <button
              type="button"
              onClick={() => setPalette(true)}
              aria-haspopup="dialog"
              aria-label={t("searchCompact")}
              className="flex h-11 min-w-11 flex-1 items-center justify-center gap-2.5 rounded-xl border border-line bg-surface px-2 text-sm text-muted transition-colors hover:border-fg/30 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-fg sm:max-w-xl sm:justify-start sm:px-3.5"
            >
              <Search className="size-[1.125rem] shrink-0" strokeWidth={1.75} aria-hidden />
              <span className="hidden min-w-0 flex-1 truncate text-start sm:block">
                {t("search")}
              </span>
              <span className="ms-auto hidden items-center gap-1 sm:flex" dir="ltr">
                <Kbd>Ctrl</Kbd>
                <Kbd>K</Kbd>
              </span>
            </button>
            {copilotUrl ? <WorkspaceAssistant lang={lang} href={workspace} /> : null}
            <div className="ms-auto flex items-center gap-1">
              {canCreateJob ? (
                <Link
                  href="/jobs/new"
                  className={buttonClass({
                    variant: "primary",
                    size: "sm",
                    className: "max-sm:hidden",
                  })}
                >
                  <Plus className="size-4" strokeWidth={2} aria-hidden />
                  {t("newJob")}
                </Link>
              ) : null}
              <ThemeToggle />
              <Notifications />
              <UserMenu orgs={orgs} />
            </div>
          </header>
          {copilotUrl ? <CopilotStrip key={pathname} prompts={prompts} /> : null}
          <main
            id="main"
            tabIndex={-1}
            className="motion-page flex-1 px-4 py-7 outline-none sm:px-6 lg:px-8"
          >
            <ReviewScope href={reviewUrl}>{children}</ReviewScope>
          </main>
        </div>
      </div>
      <CommandPalette
        capabilities={me.capabilities}
        open={palette}
        onOpenChange={setPalette}
        copilotUrl={copilotUrl}
        reviewUrl={reviewUrl}
      />
      {copilotUrl ? (
        <CopilotDock
          product="kadr"
          key={copilotOwner}
          owner={copilotOwner}
          productName={lang === "fa" ? "کادر" : "Kadr"}
          locale={lang}
          pathname={pathname}
          suggestions={prompts}
          fullHref={workspace}
        />
      ) : null}
    </div>
  );
}
