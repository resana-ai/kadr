"use client";

import { Avatar } from "@resana/ui/feedback";
import { Menu } from "@resana/ui/menu";
import { BookOpen, Building2, Languages, LogOut } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useRef } from "react";
import { useMe } from "@/components/me-context";
import { usePathname, useRouter } from "@/i18n/navigation";

export function UserMenu({ orgs }: { orgs: { id: string; name: string; role: string }[] }) {
  const t = useTranslations("shell");
  const me = useMe();
  const locale = useLocale();
  const router = useRouter();
  const pathname = usePathname();
  function switchLanguage() {
    const next = locale === "fa" ? "en" : "fa";
    const target = new URL(window.location.href);
    if (target.hash) {
      target.pathname = "/" + next + pathname;
      window.location.replace(target.href);
      return;
    }
    router.replace(pathname + target.search, { locale: next });
  }
  const logout = useRef<HTMLFormElement>(null);
  const switcher = useRef<HTMLFormElement>(null);
  const orgInput = useRef<HTMLInputElement>(null);

  const items = [
    ...orgs
      .filter((o) => o.id !== me.org.id)
      .map((o) => ({
        id: `org-${o.id}`,
        label: t("switchTo", { name: o.name }),
        icon: <Building2 className="size-4" strokeWidth={1.75} aria-hidden />,
        onSelect: () => {
          if (orgInput.current) orgInput.current.value = o.id;
          switcher.current?.requestSubmit();
        },
      })),
    {
      id: "locale",
      label: locale === "fa" ? "English" : "فارسی",
      icon: <Languages className="size-4" strokeWidth={1.75} aria-hidden />,
      onSelect: switchLanguage,
    },
    {
      id: "guide",
      label: locale === "fa" ? "راهنمای کادر" : "Kadr guide",
      icon: <BookOpen className="size-4" strokeWidth={1.75} aria-hidden />,
      onSelect: () => router.push("/docs"),
    },
    {
      id: "logout",
      label: t("signOut"),
      danger: true,
      icon: <LogOut className="size-4" strokeWidth={1.75} aria-hidden />,
      onSelect: () => logout.current?.requestSubmit(),
    },
  ];

  return (
    <>
      <Menu
        label={t("account")}
        items={items}
        trigger={(props) => (
          <button
            type="button"
            {...props}
            className="flex items-center gap-2 rounded-full py-1 pe-1 ps-3 transition-colors hover:bg-fg/5"
            aria-label={t("account")}
          >
            <span className="hidden text-end sm:block">
              <span className="block text-sm font-semibold leading-5">{me.user.name}</span>
              <span className="block text-[0.6875rem] leading-4 text-muted">{t(`roles.${me.role}`)}</span>
            </span>
            <Avatar name={me.user.name} size={34} />
          </button>
        )}
      />
      <form ref={logout} action="/api/auth/logout" method="post" hidden />
      <form ref={switcher} action="/api/session/org" method="post" hidden>
        <input ref={orgInput} type="hidden" name="org" />
        <input type="hidden" name="returnTo" value={locale === "fa" ? "/fa" : "/"} />
      </form>
    </>
  );
}
