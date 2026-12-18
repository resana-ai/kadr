import { ArrowRight, CheckCircle2 } from "lucide-react";
import type { Metadata } from "next";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { ClearDraft } from "@/components/clear-draft";
import { Link } from "@/i18n/navigation";
import { jobTitle } from "@/lib/localize";
import { loadJob } from "@/lib/site";
import type { Locale } from "@/lib/types";

type Params = Promise<{ locale: string; company: string; slug: string }>;
type Search = Promise<Record<string, string | string[] | undefined>>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "applied" });
  return { title: t("title"), robots: { index: false } };
}

export default async function AppliedPage({ params, searchParams }: { params: Params; searchParams: Search }) {
  const { locale: raw, company, slug } = await params;
  const locale = raw as Locale;
  setRequestLocale(locale);
  const query = await searchParams;
  const [job, t] = await Promise.all([loadJob(company, slug), getTranslations({ locale, namespace: "applied" })]);
  const via = (typeof query.via === "string" ? query.via : "")
    .split(",")
    .filter((channel): channel is "sms" | "email" => channel === "sms" || channel === "email")
    .map((channel) => t(`channels.${channel}`));
  const steps = t.raw("nextSteps") as string[];
  return (
    <div className="mx-auto max-w-2xl px-4 py-14 text-center sm:px-6">
      <ClearDraft id={job.id} />
      <CheckCircle2 className="mx-auto size-14 text-success" aria-hidden />
      <h1 className="mt-5 text-3xl font-bold tracking-tight">{t("title")}</h1>
      <p className="mt-4 text-lg text-muted">{t("body", { title: jobTitle(job, locale) })}</p>
      {via.length ? <p className="mt-2 text-sm font-medium">{t("sentVia", { channels: via.join(locale === "fa" ? " و " : " and ") })}</p> : null}
      <div className="surface-card mt-10 p-6 text-start">
        <h2 className="font-bold"><ArrowRight aria-hidden className="me-2 inline-block size-4 shrink-0 align-[-0.15em] text-muted" />{t("next")}</h2>
        <ol className="mt-4 grid gap-3">
          {steps.map((step, index) => (
            <li key={step} className="flex items-start gap-3">
              <span className="grid size-7 shrink-0 place-items-center rounded-full bg-brand/10 text-sm font-bold text-brand">{index + 1}</span>
              <span className="pt-0.5">{step}</span>
            </li>
          ))}
        </ol>
      </div>
      <Link href={`/c/${company}#jobs`} className="mt-8 inline-flex h-11 items-center rounded-control border border-line bg-surface px-5 font-medium hover:bg-surface-2">
        {t("moreRoles")}
      </Link>
    </div>
  );
}
