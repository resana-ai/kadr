import { Badge } from "@resana/ui/badge";
import { buttonClass } from "@resana/ui/button";
import { Card, CardBody, CardHeader } from "@resana/ui/card";
import { cn } from "@resana/ui/cn";
import { Progress } from "@resana/ui/feedback";
import { formatNumber } from "@resana/ui/jalali";
import { Check, CreditCard, ExternalLink, Gauge, Minus, Sparkles } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import type { Me } from "@/lib/types";

const METERS = [
  { limit: "ai_screenings_month", usage: "ai_screening" },
  { limit: "sms_month", usage: "sms" },
  { limit: "active_jobs", usage: "active_jobs" },
  { limit: "seats", usage: "seats" },
] as const;
const ALLOWANCES = ["storage_gb", "zip_files", "custom_domain", "approval_steps"] as const;
const FEATURES = [
  "full_reports",
  "fairness_report",
  "automation_rules",
  "api_access",
  "webhooks",
] as const;

export async function PlanSettings({
  me,
  counts,
  billingUrl,
}: {
  me: Me;
  counts: { active_jobs: number | null; seats: number | null };
  billingUrl: string | null;
}) {
  const t = await getTranslations("settings.plan");
  const locale = (await getLocale()) as "fa" | "en";
  const plan = me.plan;
  const limits = plan?.limits ?? {};
  const usage: Record<string, number | null> = { ...(plan?.usage ?? {}), ...counts };
  const planKey = (plan?.plan ?? "").replace(/^kadr-/, "");
  return (
    <div className="flex flex-col gap-6">
      <Card>
        <CardHeader
          title={t("current")}
          description={t("description")}
          icon={<CreditCard className="size-5" strokeWidth={1.75} aria-hidden />}
          action={
            billingUrl ? (
              <a href={billingUrl} className={buttonClass({ variant: "primary", size: "sm" })}>
                {t("manage")}
                <ExternalLink className="size-3.5" aria-hidden />
              </a>
            ) : null
          }
        />
        <CardBody className="flex flex-wrap items-center gap-3">
          <Sparkles className="size-6 text-violet" strokeWidth={1.75} aria-hidden />
          <span className="text-3xl font-bold tracking-tight">
            {!planKey ? t("unknown") : t.has(`plans.${planKey}`) ? t(`plans.${planKey}`) : planKey}
          </span>
          <Badge tone="violet">{me.org.name}</Badge>
        </CardBody>
      </Card>

      <details className="rounded-card border border-line bg-surface px-5">
        <summary className="min-h-11 cursor-pointer py-3 text-sm font-semibold">
          {t("compare")}
        </summary>
        <dl className="grid gap-3 pb-4 text-sm sm:grid-cols-2">
          {(["free", "team", "growth", "enterprise"] as const).map((tier) => (
            <div key={tier}>
              <dt className="font-semibold">{t(`plans.${tier}`)}</dt>
              <dd className="mt-1 text-muted">{t(`prices.${tier}`)}</dd>
            </div>
          ))}
        </dl>
      </details>
      {plan === null ? (
        <Card>
          <CardBody>
            <p role="status" className="text-sm text-muted">
              {t("unavailable")}
            </p>
            <a
              className="inline-flex min-h-11 items-center text-sm underline"
              href={`${locale === "fa" ? "/fa" : ""}/settings/plan`}
            >
              {t("refresh")}
            </a>
          </CardBody>
        </Card>
      ) : (
        <>
          <Card>
            <CardHeader
              title={t("usage")}
              description={t("usageHint")}
              icon={<Gauge className="size-5" strokeWidth={1.75} aria-hidden />}
            />
            <ul className="grid gap-px bg-line sm:grid-cols-2">
              {METERS.filter((m) => m.limit in limits).map((m) => {
                const limit = limits[m.limit] ?? null;
                const unknown = usage[m.usage] === null;
                const used = usage[m.usage] ?? 0;
                const reserved = plan.reserved?.[m.usage] ?? 0;
                const share = limit ? ((used + reserved) / limit) * 100 : 0;
                return (
                  <li key={m.limit} className="flex flex-col gap-2 bg-surface p-5">
                    <span className="flex items-baseline justify-between gap-2">
                      <span className="text-sm font-semibold">{t(`limits.${m.limit}`)}</span>
                      <span className="text-sm tabular-nums text-muted">
                        {unknown ? "—" : formatNumber(used, locale)} /{" "}
                        {limit === null ? t("unlimited") : formatNumber(limit, locale)}
                      </span>
                    </span>
                    {reserved > 0 ? (
                      <span className="text-xs text-muted">
                        {t("reserved", { count: formatNumber(reserved, locale) })}
                      </span>
                    ) : null}
                    {!unknown && limit !== null && limit > 0 ? (
                      <Progress value={Math.min(100, share)} label={t(`limits.${m.limit}`)} />
                    ) : null}
                    {unknown ? <span className="text-xs text-muted">{t("unknown")}</span> : null}
                    {!unknown && limit !== null && (share >= 80 || limit === 0) ? (
                      <span className="text-xs font-medium text-copper-700 dark:text-copper">
                        {share >= 100 || limit === 0 ? t("atLimit") : t("nearLimit")}
                      </span>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          </Card>
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader title={t("allowances")} />
              <dl className="divide-y divide-line">
                {ALLOWANCES.filter((k) => k in limits).map((k) => (
                  <div
                    key={k}
                    className="flex items-center justify-between gap-3 px-5 py-3 text-sm"
                  >
                    <dt className="text-muted">{t(`limits.${k}`)}</dt>
                    <dd className="font-bold tabular-nums">
                      {limits[k] === null ? t("unlimited") : formatNumber(limits[k] ?? 0, locale)}
                    </dd>
                  </div>
                ))}
              </dl>
            </Card>
            <Card>
              <CardHeader title={t("features")} />
              <ul className="divide-y divide-line">
                {FEATURES.filter((k) => k in limits).map((k) => {
                  const on = limits[k] === null || (limits[k] ?? 0) > 0;
                  return (
                    <li
                      key={k}
                      className={cn(
                        "flex items-center gap-3 px-5 py-3 text-sm",
                        !on && "text-muted",
                      )}
                    >
                      <span
                        className={cn(
                          "grid size-6 place-items-center rounded-full",
                          on ? "bg-success/15 text-success-700 dark:text-success" : "bg-fg/5",
                        )}
                      >
                        {on ? (
                          <Check className="size-3.5" aria-hidden />
                        ) : (
                          <Minus className="size-3.5" aria-hidden />
                        )}
                      </span>
                      <span className="flex-1">{t(`limits.${k}`)}</span>
                      <span className="sr-only">{on ? t("included") : t("notIncluded")}</span>
                    </li>
                  );
                })}
              </ul>
            </Card>
          </div>
        </>
      )}
    </div>
  );
}
