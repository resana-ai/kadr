import "server-only";
import { buttonClass } from "@resana/ui/button";
import { Skeleton } from "@resana/ui/feedback";
import { IconTile } from "@resana/ui/icon-tile";
import { ArrowUpRight, Sparkles } from "lucide-react";
import { getTranslations } from "next-intl/server";
import { CopilotLauncher } from "@/components/copilot-launcher";
import { copilotEndpoint } from "@/lib/copilot-launcher";
import { copilotUrl } from "@/lib/copilot";
import { env } from "@/lib/env";
import { readSession } from "@/lib/session";

interface Briefing {
  headline: string;
  items: { title: string; detail: string; goal: string }[];
}

function text(value: unknown, limit: number): string {
  return typeof value === "string" ? value.trim().slice(0, limit) : "";
}

export function sanitizeBriefing(data: unknown): Briefing | null {
  if (!data || typeof data !== "object") return null;
  const record = data as { headline?: unknown; items?: unknown };
  const items = (Array.isArray(record.items) ? record.items : [])
    .map((item) => {
      const value = (item ?? {}) as Record<string, unknown>;
      return {
        title: text(value.title, 120),
        detail: text(value.detail, 400),
        goal: text(value.goal, 600),
      };
    })
    .filter((item) => item.title && item.goal)
    .slice(0, 4);
  const headline = text(record.headline, 300);
  return headline || items.length ? { headline, items } : null;
}

async function load(orgId: string, lang: "fa" | "en"): Promise<Briefing | null> {
  const session = await readSession();
  if (!session.token) return null;
  try {
    const response = await fetch(
      `${env.platformUrl}/platform/v1/copilot/briefing?${new URLSearchParams({ product: "kadr", locale: lang })}`,
      {
        headers: { Authorization: `Bearer ${session.token}`, "X-Resana-Org": orgId },
        cache: "no-store",
        signal: AbortSignal.timeout(20000),
      },
    );
    return response.ok ? sanitizeBriefing(await response.json()) : null;
  } catch {
    return null;
  }
}

export function BriefingSkeleton() {
  return (
    <div aria-hidden className="ai-ring rounded-card p-5 sm:p-6">
      <div className="flex items-start gap-3">
        <IconTile tone="ai">
          <Sparkles className="ai-spark" />
        </IconTile>
        <div className="flex-1 space-y-2 pt-1">
          <Skeleton className="h-3 w-32" />
          <Skeleton className="h-5 w-4/5" />
        </div>
      </div>
      <div className="mt-4 grid gap-2 sm:grid-cols-2">
        <Skeleton className="h-16" />
        <Skeleton className="h-16" />
      </div>
    </div>
  );
}

export async function CopilotBriefing({
  orgId,
  locale,
  roles = [],
}: {
  orgId: string;
  locale: "fa" | "en";
  roles?: string[];
}) {
  const base = copilotEndpoint(process.env.RESANA_HIRE_COPILOT_URL);
  if (base)
    return (
      <CopilotLauncher
        dashboard
        base={base}
        org={orgId}
        persian={locale === "fa"}
        items={roles.map((value) => ({ value, label: value }))}
      />
    );
  const copilot = copilotUrl();
  if (!copilot) return null;
  const briefing = await load(orgId, locale);
  if (!briefing)
    return (
      <CopilotLauncher
        dashboard
        base={copilot}
        org={orgId}
        persian={locale === "fa"}
        items={roles.map((value) => ({ value, label: value }))}
      />
    );
  const t = await getTranslations("dashboard.briefing");
  return (
    <section aria-label={t("title")} className="ai-ring rounded-card p-5">
      <div className="flex flex-wrap items-start gap-3">
        <IconTile tone="ai">
          <Sparkles className="ai-spark" aria-hidden />
        </IconTile>
        <div className="min-w-0 flex-1 basis-64">
          <h2 className="eyebrow text-violet-700 dark:text-[#c4b5fd]">{t("title")}</h2>
          {briefing.headline ? (
            <p className="mt-1 text-pretty text-base font-medium leading-relaxed">
              {briefing.headline}
            </p>
          ) : null}
        </div>
        <a
          href={copilot}
          target="_blank"
          rel="noopener noreferrer"
          className={buttonClass({ variant: "ai", size: "sm" })}
        >
          <Sparkles className="size-4" strokeWidth={2} aria-hidden />
          {t("ask")}
        </a>
      </div>
      {briefing.items.length ? (
        <ul className="motion-list mt-4 grid gap-2 sm:grid-cols-2">
          {briefing.items.map((item) => (
            <li key={item.title}>
              <a
                href={copilot}
                target="_blank"
                rel="noopener noreferrer"
                className="motion-lift group flex h-full flex-col gap-1 rounded-xl border border-line bg-bg px-4 py-3 hover:border-violet/40"
              >
                <span className="flex items-start justify-between gap-2 text-sm font-semibold">
                  {item.title}
                  <ArrowUpRight
                    className="size-4 shrink-0 text-muted transition-colors group-hover:text-violet-700 rtl:-scale-x-100 dark:group-hover:text-violet"
                    aria-hidden
                  />
                </span>
                {item.detail ? (
                  <span className="line-clamp-2 text-sm text-muted">{item.detail}</span>
                ) : null}
              </a>
            </li>
          ))}
        </ul>
      ) : null}
      <p className="mt-3 text-xs text-muted">{t("note")}</p>
    </section>
  );
}
