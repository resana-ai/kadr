"use client";

import { askCopilot } from "@resana/ui/ai";
import { cn } from "@resana/ui/cn";
import { formatNumber } from "@resana/ui/jalali";
import { IconTile } from "@resana/ui/icon-tile";
import { ProductIcon } from "@resana/ui/product-icon";
import { Search, Sparkles, X } from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import { type CSSProperties, useEffect, useRef, useState } from "react";
import { useMe } from "@/components/me-context";
import { Link, usePathname } from "@/i18n/navigation";
import { NAV, NAV_GROUPS } from "./nav";

export function Sidebar({
  open,
  onClose,
  approvals,
  copilotUrl = null,
  reviewUrl = null,
}: {
  open: boolean;
  onClose: () => void;
  approvals: number;
  copilotUrl?: string | null;
  reviewUrl?: string | null;
}) {
  const t = useTranslations("nav");
  const plans = useTranslations("settings.plan.plans");
  const locale = useLocale() as "fa" | "en";
  const pathname = usePathname();
  const me = useMe();

  useEffect(() => {
    onClose();
  }, [pathname, onClose]);

  const [query, setQuery] = useState("");
  const drawer = useRef<HTMLElement>(null);
  const search = useRef<HTMLInputElement>(null);
  const label = locale === "fa" ? "جست‌وجو در منو" : "Filter navigation";
  const term = query.trim().toLocaleLowerCase(locale);
  const items = NAV.filter(
    (item) => (!item.capability || (me.capabilities[item.capability] ?? "none") !== "none") &&
      (!term || t(item.key).toLocaleLowerCase(locale).includes(term)),
  );
  useEffect(() => {
    if (!open) return;
    const wide = window.matchMedia("(min-width: 64rem)");
    const resize = () => { if (wide.matches) onClose(); };
    wide.addEventListener("change", resize);
    const body = document.body;
    const overflow = body.style.overflow;
    body.style.overflow = "hidden";
    drawer.current?.querySelector("button")?.focus();
    return () => {
      wide.removeEventListener("change", resize);
      body.style.overflow = overflow;
      document.getElementById("kadr-nav-trigger")?.focus();
    };
  }, [open, onClose]);
  const planKey = (me.plan?.plan ?? me.org.plan ?? "free").replace(/^kadr-/, "");
  const limit = me.plan?.limits.ai_screenings_month ?? 0;
  const used = me.plan?.usage.ai_screening ?? 0;

  return (
    <>
      <div
        aria-hidden
        onClick={onClose}
        className={cn(
          "fixed inset-0 z-30 bg-ink-950/50 backdrop-blur-[2px] transition-opacity lg:hidden",
          open ? "opacity-100" : "pointer-events-none opacity-0",
        )}
      />
      <aside
        id="kadr-nav"
        ref={drawer}
        role={open ? "dialog" : undefined}
        aria-modal={open || undefined}
        aria-label={t("label")}
        onKeyDown={(event) => {
          if (event.key === "Escape" && (open || query)) {
            event.preventDefault();
            if (query) {
              setQuery("");
              search.current?.focus();
            } else onClose();
          }
          if (open && event.key === "Tab") {
            const choices = [...event.currentTarget.querySelectorAll<HTMLElement>("button,input,a[href]")];
            const first = choices.at(0), last = choices.at(-1);
            if (event.shiftKey && event.target === first) { event.preventDefault(); last?.focus(); }
            else if (!event.shiftKey && event.target === last) { event.preventDefault(); first?.focus(); }
          }
        }}
        className={cn(
          "fixed inset-y-0 start-0 z-40 flex w-72 flex-col text-chrome transition-transform duration-300 ease-[var(--ease-flow)] max-lg:app-frame lg:static lg:z-auto lg:h-dvh lg:w-[15.5rem] lg:shrink-0",
          open ? "translate-x-0" : "max-lg:invisible max-lg:ltr:-translate-x-full max-lg:rtl:translate-x-full",
        )}
      >
        <div className="flex h-[4.25rem] shrink-0 items-center gap-3 px-5">
          <ProductIcon size={34} />
          <div className="min-w-0 leading-tight">
            <p className="text-[1.0625rem] font-bold tracking-tight">{t("product")}</p>
            <p className="truncate text-xs text-chrome-muted">{me.org.name}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label={locale === "fa" ? "بستن منو" : "Close navigation"}
            className="ms-auto grid size-11 shrink-0 place-items-center rounded-xl hover:bg-chrome-hover lg:hidden"
          >
            <X size={18} aria-hidden />
          </button>
        </div>
        <label className="mx-3 mb-2 flex min-h-11 items-center gap-2 rounded-xl border border-chrome-line px-3 focus-within:outline-2">
          <Search size={16} aria-hidden />
          <input
            ref={search}
            type="search"
            autoComplete="off"
            className="min-w-0 flex-1 bg-transparent text-sm outline-none focus-visible:outline-none!"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder={label}
            aria-label={label}
          />
        </label>
        <nav className="flex-1 overflow-y-auto px-3 pb-4">
          {term && items.length === 0 ? <p className="px-3 py-4 text-sm" role="status">
            {locale === "fa" ? "بخشی پیدا نشد." : "No matching pages."}
          </p> : null}
          {reviewUrl || copilotUrl ? (
            <a
              href={reviewUrl ?? copilotUrl ?? undefined}
              target="_blank"
              rel="noopener noreferrer"
              onClick={(event) => {
                if (reviewUrl || event.metaKey || event.ctrlKey || event.shiftKey) return;
                event.preventDefault();
                onClose();
                askCopilot();
              }}
              className="ai-ring mb-1 mt-1 flex h-11 items-center gap-2.5 rounded-[0.75rem] px-2 text-sm font-semibold text-chrome transition-transform duration-150 hover:-translate-y-px focus-visible:outline-chrome-accent"
              style={
                {
                  "--ai-ring-fill": "color-mix(in oklab, var(--frame) 88%, white)",
                } as CSSProperties
              }
            >
              <IconTile tone="ai" size="sm">
                <Sparkles className="ai-spark" aria-hidden />
              </IconTile>
              <span className="flex-1 truncate">{t("copilot")}</span>
              <span className="rounded-md bg-white/10 px-1.5 py-0.5 text-[0.625rem] font-bold tracking-wider">
                AI
              </span>
            </a>
          ) : null}
          {NAV_GROUPS.map((group) => {
            const members = items.filter((item) => item.group === group);
            if (members.length === 0) return null;
            return (
              <div key={group} className="mt-5 first:mt-2">
                <p className="eyebrow px-3 pb-2 text-chrome-faint">{t(`groups.${group}`)}</p>
                <ul className="flex flex-col gap-0.5">
                  {members.map(({ href, key, icon: Icon, exact }) => {
                    const active = exact
                      ? pathname === href
                      : pathname === href || pathname.startsWith(`${href}/`);
                    return (
                      <li key={key}>
                        <Link
                          href={href}
                          onClick={() => { if (open) { setQuery(""); onClose(); } }}
                          aria-current={active ? "page" : undefined}
                          className={cn(
                            "group relative flex h-9 max-lg:h-11 items-center gap-3 rounded-[0.5625rem] px-3 text-sm font-medium transition-colors focus-visible:outline-chrome-accent",
                            active
                              ? "bg-chrome-active text-chrome"
                              : "text-chrome-muted hover:bg-chrome-hover hover:text-chrome",
                          )}
                        >
                          <span
                            aria-hidden
                            className={cn(
                              "absolute inset-y-1.5 -start-3 w-[3px] rounded-e-full bg-chrome-accent transition-opacity",
                              active ? "opacity-100" : "opacity-0",
                            )}
                          />
                          {active ? (
                            <IconTile size="sm" className="-ms-1">
                              <Icon aria-hidden />
                            </IconTile>
                          ) : (
                            <Icon
                              className="size-[1.125rem] shrink-0 transition-transform duration-200 group-hover:scale-110"
                              strokeWidth={1.75}
                              aria-hidden
                            />
                          )}
                          <span className="flex-1 truncate">{t(key)}</span>
                          {key === "approvals" && approvals > 0 ? (
                            <span className="grid h-5 min-w-5 place-items-center rounded-md bg-chrome-accent px-1.5 text-[0.6875rem] font-bold tabular-nums text-ink-950">
                              {formatNumber(approvals, locale)}
                            </span>
                          ) : null}
                        </Link>
                      </li>
                    );
                  })}
                </ul>
              </div>
            );
          })}
        </nav>
        <div className="mx-3 mb-3 shrink-0 rounded-xl border border-chrome-line bg-white/[0.04] px-3.5 py-3">
          <div className="flex items-baseline justify-between gap-3">
            <p className="text-xs text-chrome-muted">{t("plan")}</p>
            <p className="text-xs font-semibold capitalize">{plans.has(planKey) ? plans(planKey) : planKey}</p>
          </div>
          {limit ? (
            <div className="mt-2.5">
              <div className="h-1 overflow-hidden rounded-full bg-white/10">
                <div
                  className="motion-bar h-full rounded-full bg-chrome-accent"
                  style={{ width: `${Math.min(100, (used / limit) * 100)}%` }}
                />
              </div>
              <div className="mt-2 flex justify-between gap-3 text-[0.6875rem] text-chrome-muted">
                <span>{t("screenings")}</span>
                <span className="tabular-nums" dir="ltr">
                  {formatNumber(used, locale)}/{formatNumber(limit, locale)}
                </span>
              </div>
            </div>
          ) : null}
        </div>
      </aside>
    </>
  );
}
