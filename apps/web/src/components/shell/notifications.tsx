"use client";

import { relativeTime } from "@resana/ui/jalali";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bell } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { useEffect, useRef, useState } from "react";
import { Link } from "@/i18n/navigation";
import type { Notification } from "@/lib/types";

export function Notifications() {
  const t = useTranslations("shell");
  const locale = useLocale() as "fa" | "en";
  const [open, setOpen] = useState(false);
  const root = useRef<HTMLDivElement>(null);
  const client = useQueryClient();
  const { data } = useQuery({
    queryKey: ["notifications"],
    queryFn: async () => {
      const res = await fetch("/api/notifications");
      return (await res.json()) as { items: Notification[]; unread: number };
    },
    refetchInterval: 30_000,
  });

  useEffect(() => {
    if (!open) return;
    function onDown(event: MouseEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", onDown);
    return () => document.removeEventListener("mousedown", onDown);
  }, [open]);

  async function markRead() {
    await fetch("/api/notifications", { method: "POST" });
    await client.invalidateQueries({ queryKey: ["notifications"] });
  }

  const unread = data?.unread ?? 0;
  return (
    <div
      ref={root}
      className="relative"
      onKeyDown={(event) => {
        if (open && event.key === "Escape") {
          event.preventDefault();
          setOpen(false);
          event.currentTarget.querySelector("button")?.focus();
        }
      }}
      onBlur={(event) => {
        if (event.relatedTarget && !event.currentTarget.contains(event.relatedTarget)) setOpen(false);
      }}
    >
      <button
        type="button"
        aria-label={unread ? t("notificationsUnread", { count: unread }) : t("notifications")}
        aria-expanded={open}
        onClick={() => {
          setOpen((o) => !o);
          if (!open && unread) void markRead();
        }}
        className="relative grid size-10 place-items-center rounded-full text-muted transition-colors hover:bg-fg/5 hover:text-fg"
      >
        <Bell className="size-5" strokeWidth={1.75} aria-hidden />
        {unread ? <span className="absolute end-2 top-2 size-2.5 rounded-full bg-red-copper ring-2 ring-surface" /> : null}
      </button>
      {open ? (
        <div className="absolute end-0 top-full z-50 mt-2 w-80 max-sm:-end-10 max-sm:max-w-[calc(100vw-2rem)] animate-pop overflow-hidden rounded-xl border border-line bg-surface shadow-xl">
          <p className="border-b border-line px-4 py-3 text-sm font-bold">{t("notifications")}</p>
          <ul className="max-h-[min(24rem,65dvh)] overflow-y-auto">
            {(data?.items ?? []).length === 0 ? (
              <li className="px-4 py-8 text-center text-sm text-muted">{t("noNotifications")}</li>
            ) : (
              data?.items.map((n) => (
                <li key={n.id} className="border-b border-line last:border-0">
                  <Link
                    href={n.link ?? "/"}
                    onClick={() => setOpen(false)}
                    className="block px-4 py-3 transition-colors hover:bg-fg/[0.03]"
                  >
                    <p className="text-sm font-medium">{n.title}</p>
                    {n.body ? <p className="mt-0.5 line-clamp-2 text-xs text-muted">{n.body}</p> : null}
                    <p className="mt-1 text-[0.6875rem] text-muted">{relativeTime(n.created_at, locale)}</p>
                  </Link>
                </li>
              ))
            )}
          </ul>
        </div>
      ) : null}
    </div>
  );
}
